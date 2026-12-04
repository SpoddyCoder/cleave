# Preset screening plan

Presets that are picked automatically (Populate list, Generate, a new project's first fill) are often broken: they fail to load, stay black, or wash out to white. Preset checks find those presets, blacklist them with a reason, tell the user, and let them review and restore the results in preset curation mode.

Phases:

- **Phase 1: framework, UI, CLI, and load errors.** The checker, the verdict cache, blacklist reasons, the scan dialog with time estimates, vet on pick, review in curation mode, the CLI, and the first check.
- **Phase 1.1: parallel checks.** Several checker processes at once, if measurements show a real speed-up.
- **Phase 1.2: no blacklisting during playback.** Remove live load-failure blacklisting; only checks blacklist.
- **Phase 2: too dark.** A rendering check on the framework that fails presets that show nothing.
- **Phase 3: whiteout.** A second rendering check, sharing the render pass with phase 2.
- **Phase 4: faded.** A third rendering check for pale, dull, or plain presets that whiteout misses, sharing the whiteout run.

Related: [AGENTS.md](../../../AGENTS.md) (editor first), [projectm-api-coverage.md](../projectm-api-coverage.md), [windows-freeze.md](../windows-freeze.md).

---

## Decisions

Settled with the user:

- **Scans blacklist, then tell.** Every finding is blacklisted at once with its reason, then a summary says what was blacklisted and why. There is no approve-first list.
- **Restore sticks.** Restoring a preset that a check blacklisted exempts it from every automatic check. The user can still blacklist it by hand.
- **Vet on pick is opt-in, one setting per check.** Three settings, all off by default, kept in the user config (app-wide, not per project).
- **Review lives in preset curation mode only.** Normal editing keeps one flat Blacklisted collection.
- **Test audio is real music.** A 30 s clip from the middle of the user's own track *Sights and Sounds* (142.7-172.7 s of the full mix, steady at about -11 to -12 dB RMS), saved as [assets/preset-screening-audio.flac](../../../assets/preset-screening-audio.flac) (stereo, 44.1 kHz, 3.7 MB, 50 ms fades at each end). It is the user's own music, so it can ship. Verdicts do not depend on the open project.
- **Every scan shows an estimate** for each check and for the total, based on how many presets still need checking.

Settled in this plan:

- **Name.** The feature is called **Screen presets** (page Presets > Screening). *Presets > Check for new presets* rebuilds the file index.
- **The checker runs in a child process.** Some presets hang or crash libprojectM. Running in the editor's own process would take the editor down with them. The child is `cleave screen-presets --worker` (the frozen exe, with no console window). It opens its own hidden GL window, the way offline render does (`pygame.OPENGL | pygame.HIDDEN` in `cleave/viz/render.py`), and sends one JSON line per preset on stdout. The editor reads verdicts on a thread and writes them on the main thread. If the child crashes, the preset it was on fails as a load error ("crashed projectM") and a new child picks up from the next preset. A preset that has not finished after 15 s fails as "timed out" and the child is killed.
- **Old curation backups still restore.** Backups are user files, so format 2 backups keep reading, with every blacklist mark as "blacklisted by you". New backups are format 3.

---

## Data model (phase 1)

`cleave/preset_library.py`, schema version 4, through `_UPGRADES[3]`:

```sql
ALTER TABLE blacklist ADD COLUMN reason TEXT NOT NULL DEFAULT 'manual';
ALTER TABLE blacklist ADD COLUMN detail TEXT NOT NULL DEFAULT '';
CREATE TABLE check_exempt (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE check_verdicts (
    hash TEXT NOT NULL,
    check_id TEXT NOT NULL,       -- 'load_error' | 'too_dark' | 'whiteout'
    cache_key TEXT NOT NULL,      -- check version + libprojectM version + thresholds
    passed INTEGER NOT NULL,
    detail TEXT NOT NULL,
    PRIMARY KEY (hash, check_id)
);
```

- `BlacklistReason = Literal["manual", "load_error", "too_dark", "whiteout"]`. `set_blacklisted(path, on, reason="manual", detail="")`; `blacklist_reason(path)`.
- Unblacklisting a preset whose reason is not `manual` also adds it to `check_exempt`. Blacklisting by hand removes the exemption; the user has now judged it again.
- A verdict counts only while its `cache_key` matches the current one. A new libprojectM build or a threshold change re-checks presets without deleting anything. Each check has a `CHECK_VERSION` constant to bump when its algorithm changes.
- Collections: `"blacklisted"` stays the flat collection for normal editing. Curation mode adds `"blacklisted_manual"`, `"blacklisted_load_error"`, `"blacklisted_too_dark"`, and `"blacklisted_whiteout"` (labels: *Blacklisted by you*, *Load errors*, *Too dark*, *Whiteout*). Phase 1 adds the first two; each later phase adds its own.
- `CurationEntry` gains `blacklist_reason` and `check_exempt`; `preset_curation.py` writes format 3 and reads 2 and 3. `CurationCounts.summary` splits blacklist marks into "by you" and "by checks".

---

## Checker framework (phase 1)

New pygame-free package `cleave/preset_screening/`:

- `checks.py`: `CheckId`, labels, `CHECK_VERSION`s, thresholds, `cache_key()`, and the `Verdict(hash, check_id, passed, detail)` dataclass.
- `estimate.py`: per-preset cost model (below).
- `audio.py`: loads the test clip once (`soundfile`) and gives the PCM for each frame at the check fps.
- `runner.py`: one projectM instance at 1280x720 on a hidden window (see *Render size* under Phase 3 as built). For each preset: load, then step frames with `set_frame_time` at a fixed 30 fps, feeding the matching audio. Hidden windows don't wait for vsync, so this runs faster than real time. Each frame goes to the requested checks' analysers. Analysers get the frame's luma.
  - **Frame rate stays at 30 fps.** Feedback and washout build up per frame, not per second, so a lower frame rate would change how presets behave and give wrong verdicts. Speed comes from stopping early, not from skipping frames.
  - **Stopping early.** Each analyser reports *pass*, *fail*, or *undecided* after every sample, and gives a verdict once the result can no longer change. The run stops when every requested check has decided, or at the longest window any of them needs. Load errors alone stop after a few frames. Most presets are healthy and pass the render checks early, so a typical preset costs far less than the full window.
  - The 30 s clip is longer than any default window. The extra length leaves room for calibration runs and longer windows later.
- `worker.py`: the `--worker` loop. It takes preset paths and settings on stdin as JSON, sends `{"hash", "verdicts": [...], "elapsed"}` per preset, and sends heartbeats so the editor can tell a hang from a slow preset.
- `scan.py`: the parent side, used by both the editor and the CLI. It spawns and restarts the child, applies the timeout, and returns verdicts through a callback. It decides which presets need work: indexed presets in scope, minus manual blacklist marks, `check_exempt`, and presets with a current verdict for every requested check.

The editor side is `cleave/viz/preset_screening_controls.py`, modelled on `PresetRescanController` (worker thread, modal progress, Cancel, `tick()` on the main thread). Applying a verdict writes `check_verdicts` and, on a failure, `set_blacklisted(..., reason=check_id, detail=...)`. Cancel keeps everything checked so far, so the next scan carries on where it stopped.

### Time estimates

`estimate.py` gives seconds per preset for each check, from defaults measured on a reference machine in phase 1. After every scan the measured rate is written to the user config (`preset_checks.rates`), so later estimates match this machine. The estimate is `unchecked presets x average cost`. Because of early stopping, the cost is the measured average per preset, not the full window. Render checks share one run, so dark plus whiteout costs about one whiteout run, not two. Child restarts add a fixed allowance. With parallel checks (phase 1.1), the estimate divides by the measured speed-up for the number of checkers, not by the number of checkers itself.

- In the dialog, each checkbox shows its own estimate (for example *Load errors, about 6 min*), and a total under them updates as boxes change. "Unchecked" counts are per check, so a check that is mostly cached shows a short time.
- During the scan, the progress dialog shows `done / total`, the preset name, and *About N min left* from the live rate.

---

## UI (phase 1)

### Check presets dialog

**Settings > Preset Library > Check presets...** (`settings.check_presets` in `cleave/viz/commands.py`, an inspector button beside Rescan presets). Disabled while a rescan or check is running.

- **Scope:** *All presets* or *This layer's folder* (the focused layer's browse folder or collection).
- **Checks:** a checkbox per check with its estimate. Phase 1 shows only *Load errors*; phases 2 and 3 add theirs.
- **Re-check presets checked before:** off by default. On ignores cached verdicts, but not exemptions.
- Buttons: **Check** and **Cancel**. Esc cancels.

### Telling the user

- **After a scan:** a modal. *Checked 9,812 presets in 41 min. Blacklisted 213: 120 load errors, 70 too dark, 23 whiteout.* With buttons **Review in curation mode** (goes through the usual unsaved-changes prompt) and **Close**. When nothing was found: *Checked N presets. No problems found.*
- **After vet on pick:** a panel notification on the layer. *Replaced 3 presets that failed checks (2 load errors, 1 too dark). Review them in preset curation mode.*
- **Nothing during playback.** Only a check (a scan or vet on pick) blacklists. A preset that fails while it plays gets the usual black layer and transport message, and nothing else (phase 1.2).

### Vet on pick

Three settings, stored in a new `preset_checks:` section of the user config (`cleave/user_config.py`, schema beside `config_schema/editor.py`): `vet_load_errors`, `vet_too_dark`, `vet_whiteout`, all `false`. They sit with the other editor preferences under Settings, on a *Preset checks* page or group. Each setting's help line gives the rough cost per picked preset.

Where picks happen:

- `populate_from_directory` and `populate_from_cue_marker_roles` (`cleave/viz/preset_list_populate.py`), used by Populate list and Generate.
- `fill_new_project_preset_lists` (`cleave/preset_list_fill.py`), on the loading screen after a stem split.

Vetting runs after a pick and before the presets are copied into the project. Picked presets without a current verdict go to one checker run. Failures are blacklisted and swapped for fresh picks from the same pool, excluding failures. This repeats up to five rounds or until the pool runs out, then keeps the shorter list and says so. Presets with a cached pass are not run again. The run shows progress in the window: a modal for Populate and Generate, and the loading screen for a new project. Cancel keeps the picks as they are. For Generate, all of this stays inside the Generate edit, so undo and rollback still cover it.

### Review in preset curation mode

- In curation mode, the top-level Blacklisted entry becomes a folder like Favourites. It holds **All blacklisted**, **Blacklisted by you**, and one folder per check, each showing its count. Outside curation mode it stays one flat collection.
- A preset blacklisted by a check shows its reason and detail in the marker tooltip (for example *Blacklisted: load error (shader failed to compile)*).
- To restore a preset, the user stops blacklisting it the usual way (hotkey **b** or the context menu). That restores it at once and exempts it from checks. The notification says so: *Removed from blacklist. Checks will skip this preset.*
- A right-click on a reason folder offers **Restore all in this folder...**, behind a confirm with the count.

---

## CLI (phase 1)

```
cleave screen-presets [--load-errors] [--too-dark] [--whiteout] [--folder PATH]
                     [--recheck] [--estimate] [--dry-run]
```

- With no check flags, it runs every check that exists. `--estimate` prints the counts and estimate, then exits. `--dry-run` reports what it would blacklist without writing anything.
- Like `backup` and `restore`, it needs the editor closed, since the editor reads curation when it starts. It writes the library itself and prints progress and a summary to stderr.
- `--worker` is internal: the editor's child process. It is hidden from `--help`.
- It needs a display for the hidden GL window, so it is not a headless CI command. CI covers the analysers and the scan logic with synthetic frames, not the GL path.

---

## Phase 1: load errors

What libprojectM reports, and what counts:

| Signal | Source | Verdict |
| --- | --- | --- |
| Switch failed (parse error, unreadable file) | switch-failed callback (already wired in `cleave/projectm.py`) | **Fail.** The preset does not display. |
| Child crashed or hung | `scan.py` | **Fail**, detail "crashed projectM" or "timed out". |
| Shader failed to compile or translate | Error-level log line during load or the first frames | **Recorded, not failed** until the survey below says otherwise. projectM falls back to a default shader, so the preset displays, though not as written. |
| Missing texture, other warnings | Warning-level log lines | **Pass.** projectM uses a fallback. |

The runner drains the instance's log queue after each load and after the first frames, and tags lines to the preset being checked. Log lines are kept in `detail` even on a pass, so curation tooltips can show them later.

**Survey first.** Before fixing the shader-error rule, run the checker over a whole large library (Cream of the Crop or similar) with `--dry-run`. Count each kind of error line, and look at about 30 presets with shader errors in curation mode. If most look broken, shader errors fail too, under the same *Load errors* folder with their own detail. If not, they stay recorded only. Write the result into this plan.

Also in phase 1: measure the default per-preset costs for `estimate.py` on the dev machine and on Windows. Measure load only, plus the render loop's cost per second of preset time, so phases 2 and 3 can turn window lengths and early-stop rates into averages.

Packaging: add `assets/preset-screening-audio.flac` to the datas in `packaging/cleave.spec`.

### Phase 1 tests (`tests/cleave/`)

- Library: schema upgrade from 3 to 4 keeps existing blacklist marks as `manual`; restoring a checked mark exempts it; a manual mark clears the exemption; a stale `cache_key` counts as unchecked; the reason collections.
- Curation backup: format 3 round trip; format 2 restores with `manual` reasons.
- Scan: picking what needs work (scope, cache, exemptions, manual marks); a crash and a timeout become load errors and the scan continues; cancel keeps finished verdicts.
- Estimate: counts per check, shared render cost, learned rates.
- Vet on pick: failures replaced from the pool, exhausted pools, cached passes not re-run, and each setting gates its own check.
- Worker protocol: JSON lines round trip.

### Phase 1 docs

Changelog *Added* bullets: Check presets, vet on pick settings, reasons in curation mode, `cleave screen-presets`. In [README.md](../../../README.md) and the [user guide](../../user-guide/README.md): a new *Checking presets for problems* section (dialog, estimates, what happens after, vet on pick, review and restore), and updates to the preset curation mode section, the Blacklisted collection text, and the CLI table. Update help content in `cleave/viz/help_content.py`. New screenshots for the dialog and the curation folders.

---

## Phase 1.1: parallel checks

Checking presets is mostly CPU work: parsing the file, translating and compiling shaders, and running the per-frame expressions. The GPU does little per preset, so several checkers at once may help on a multi-core machine.

- **Measure first.** Time a fixed set of about 500 presets with 1, 2, 3, and 4 checker processes, on the dev machine and on Windows (frozen build), for load errors only and for a render check. Ship parallel checks only if 2 or more checkers give at least about 1.5x. Record the results here.
- **How it works.** `scan.py` runs N child processes. Each has its own hidden window and GL context, and each takes the next preset from a shared queue. A crash or timeout restarts only that child. Verdicts are written on the editor's main thread as they arrive, so results and progress look the same as with one checker.
- **How many.** The default comes from the measurements: about half the CPU cores, capped at the best measured count (likely 2-3). Each child holds its own projectM and textures, so the cap also bounds memory. There is no editor setting unless the measurements vary widely between machines. The CLI gets `--jobs N` for tuning and benchmarking.
- **Vet on pick** uses at most 2 checkers. Its batches are small, and starting a child costs about as much as checking a few presets.
- **Estimates** use the measured speed-up for the chosen count (see Time estimates).
- **Tests:** the queue gives each preset to one child exactly once, a crash in one child leaves the others running, cancel stops all children, and verdicts from several children land with nothing lost.

---

## Phase 1.2: no blacklisting during playback

With *check picks for load errors* on, a preset that fails to load while it plays is blacklisted as a load error. This goes. Only checks blacklist: a scan, or vet on pick.

Why:

- **Not a controlled check.** A scan judges every preset under the same conditions: a fresh projectM, the test audio, a known build. A failure during playback can come from something passing, such as a file being written, a slow network drive, or a texture path the project sets, and it still blacklists the preset for good.
- **It changes the library while you perform.** A blacklist mark appears mid-session from something you did not ask for, and the notification interrupts.
- **One setting, two jobs.** *Check picks for load errors* is about picks. Blacklisting during playback is unrelated, and you cannot have one without the other.
- **Not needed.** A failing preset already plays black with a transport message and a red warning sign, so you can blacklist it by hand (B) if you want. Check presets finds the rest.

Remove:

- `blacklist_live_failure` and `LIVE_FAILURE_TEXT` in `cleave/viz/preset_screening_controls.py`, and `note_live_load_failure` in `cleave/viz/controls.py`.
- The callback that only fed them: `on_preset_load_failure` in `cleave/viz/app.py` and `cleave/viz/layer_pipeline.py`, and `on_load_failure` in `cleave/projectm_health.py`. The black layer, the transport message, and the warning sign stay as they are.
- `test_live_failure_blacklists_only_with_the_setting_on` in `tests/cleave/viz/test_preset_screening_controls.py`, plus any `projectm_health` test that covers the callback.
- Docs: the *Also blacklists a preset that fails to load while it plays* help line in `cleave/viz/row_specs/settings.py`; the matching sentence in the Unreleased *check picks for load errors* changelog bullet (edit the bullet in place, since it has not shipped); and *With it on, a preset that fails to load while it plays is blacklisted too* in the user guide's *Checking picks as they happen*.

---

## Phase 2: too dark

**What it catches.** Presets that show nothing: they stay black, or so dim and murky that nothing reads. "Mostly black" is not the test. A thin bright waveform on black is one of the most useful presets in a layer stack (add or screen over other layers), and a mostly-black rule would blacklist it. Scans blacklist first and tell you after, so every false positive is a preset you have to find in curation mode. The rule leans towards passing.

### Measurement

- **A frame is dark when nothing in it is visible**: its 99.9th-percentile luma (Rec. 709, 0-1) is below the *visible* level (about **0.15**, calibrated below). A thin bright line lifts the 99th percentile and passes. A black frame, or a dim murky one, does not.
- **Thin lines must survive the readback.** Downsampling by averaging smears a 1-pixel line into grey, which looks dark. Read back the full 320x180, or downsample with max-pooling, so the brightest pixels survive. Test a 1-pixel line on black.
- The dark-pixel share (luma below 0.08) is still worked out per frame, but only for the detail text, not the verdict.

### Verdict and stopping early

- Skip the first 3 s, which covers fade-in and feedback warm-up. Sample at 10 fps from 3 s to 10 s (70 samples). The preset fails when at least 90% of samples are dark. Requiring most frames keeps presets that pulse dark between beats, and the music keeps silence from causing false results.
- Once more than 10% of the window's samples (8) are not dark, the preset can no longer fail, so it passes and the run stops. A healthy preset passes at about 4 s of preset time; only dark or nearly dark presets run the whole 10 s.
- **Detail** (in the tooltip): the median dark share and the brightest level as a percentage, such as *nothing visible: 98% black, brightest 4%*.

### Threshold in Settings, not the dialog

- **One setting**, `dark_strictness`, on *Settings > Preset Library > Checks*: **Lenient / Normal / Strict**. Each maps to a *visible* level (lenient fails only near-pure black). Normal is the default, and calibration sets the three levels. The scan dialog has no threshold row.
- Both Check presets and vet on pick read it, so a pick is judged the same way a scan would judge it. There is no "last value the dialog used".
- The level goes into the too-dark `cache_key`, so changing it re-checks presets on the next scan.
- **Changing it is safe to try.** A re-check that passes a preset this check blacklisted lifts the mark (phase 1 as built). Loosening the setting and running Check presets gives back what the stricter level took. The help line says so: *Running Check presets again after loosening this restores presets it no longer counts as too dark.*
- The help line for `vet_too_dark` gives the cost per picked preset: about 4 s of preset time for a healthy preset, run faster than real time.

### No live detection

Darkness is judged only with the test audio, never from playback. A quiet stem, low layer opacity, a blend mode, or the song's own dynamics make healthy presets look dark during playback. This matches phase 1.2: only checks blacklist.

### Dialog, summary, and review

- **Dialog.** A *Too dark* checkbox beside *Load errors*, with its estimate in the info line (shared render cost is already modelled). The dialog remembers which boxes were ticked last; the first time, both are ticked.
- **Summary and progress.** These already count by reason; *too dark* is one more reason.
- **Review.** A *Too dark* folder under Blacklisted in curation mode, with the tooltip detail. Selecting a preset there plays it on the curation layer, so you can judge it by eye. Check that curation mode does this, since this check needs it more than load errors did.
- **Everything else that lists reasons**: *Settings > Dev Tools > Reset blacklists* gets a *Too dark* row (it also forgets too-dark verdicts), `cleave reset-blacklists` gets `--too-dark`, and the library overview counts too-dark marks with the other check marks.

### Timeout scales with the render window

`PRESET_TIMEOUT_SEC` (15 s of wall time) was set for load errors, which render 3 frames. A heavy per-pixel preset rendering 10 s of preset time on a slow Windows GPU can pass 15 s and fail as "timed out", which blacklists it as a load error. A healthy preset in the wrong folder, with the wrong reason, is the worst result this feature can give.

- The timeout becomes a budget per request: a base for load and compile (15 s) plus the longest render window asked for, times a margin (2x). For dark: 15 + 2 x 10 = 35 s. Phase 3 (15 s window) gets 45 s without further changes.
- A hang is still caught: heartbeats show the child is alive, and the budget limits a preset that never finishes.
- Estimates are unaffected; they use measured averages.

### Calibrate

The rule is already "nothing visible", so calibration tunes it rather than deciding whether it works.

- Run over the whole library with `--dry-run` at three *visible* levels (about 0.08, 0.15, 0.25) and record how many presets fail at each.
- Look at about 20 presets near each cut in curation mode. Watch for dim but readable presets (fail at Strict, pass at Normal) and line-on-black presets (must pass at every level).
- Set the Lenient / Normal / Strict levels and write the counts and levels into this plan.
- Measure the render cost per second of preset time on the dev machine and the frozen Windows build. That gives the `estimate.py` default for a dark run: load + about 4 s of preset time for a typical pass.

### Build list

- `cleave/preset_screening/`: the dark analyser, `CHECK_LABEL` / `CHECK_VERSION` / `CHECK_NOUN` entries, the dark level in `cache_key`, the render loop in `runner.py` with max-pooled readback, and the timeout budget in `scan.py`.
- `cleave/preset_library.py`: `"too_dark"` reason and the `"blacklisted_too_dark"` collection (*Too dark*).
- `cleave/config_schema/preset_screening.py`: `vet_too_dark` (off) and `dark_strictness` (normal), with Settings rows and help lines.
- Vet on pick: `vet_too_dark` gates the dark check in `vet.py`.
- CLI: `--too-dark` on `screen-presets` and `reset-blacklists`.
- Reset blacklists dialog row and library overview count.

### Tests

- Analyser on synthetic frames: steady black, fade-in after 3 s, beat-pulsed dark, a 1-pixel bright line on black (passes, including through the readback downsample), dim murky frames (fails at Strict, passes at Lenient), and stopping early after 8 bright samples.
- The level in `cache_key`: changing strictness makes earlier dark verdicts stale; a re-check pass lifts a too-dark mark with no exemption.
- Timeout budget: load-only and dark requests get the right limits; a slow preset under budget passes.
- Vet on pick: `vet_too_dark` gates the check alone; failures are replaced.
- Reset blacklists: the too-dark row frees those marks and forgets those verdicts.

### Docs

Changelog *Added* bullets: the Too dark check, *check picks for too dark*, the strictness setting, the curation folder, and the CLI flags. User guide *Checking presets for problems*: add Too dark to the checks table in plain words (*presets that show nothing: black or too dim to read; thin lines on black are kept*), the strictness setting and how loosening it restores presets, the vet row, and the Reset blacklists row. README CLI table. Help content in `cleave/viz/help_content.py`. Retake the dialog and curation folder screenshots.

---

## Phase 3: whiteout

- **Measurement.** Per sampled frame: the share of pixels with luma above 0.92. A frame is washed out when that share is at least 95%.
- **Verdict.** "Washes out after a short time" means judging late frames, not early ones. The default window is 15 s. Skip the first 5 s, then sample at 10 fps from 5 s to 15 s. The preset fails when it stays washed out for 5 s in a row inside the window, and stops there. A preset that flashes white on beats but recovers passes at 15 s.
- **Cost.** A preset that never washes out can't be passed before the window ends, so whiteout is the check that sets scan time. Every healthy preset runs the full 15 s of preset time. That is why the window length comes from calibration, not a guess.
- **Detail.** When it first stayed washed out and the median bright share (*white from 7 s, 99%*).
- Shares the render run with phase 2. The dark verdict is usually settled by about 4 s, and the run carries on to 15 s only for whiteout, so dark plus whiteout costs the same as whiteout alone.
- **Calibrate the length first.** Run 30 s (the whole clip) on a random sample of about 500 presets and record when each one starts its first 5 s washed-out stretch. Set the window end to the shortest length that catches about 95% of those washouts, rounded up to a whole second. If that is near 15 s, keep 15 s. If washouts often start later, take the longer window and say what it costs in the estimates. Write the timings and the chosen length into this plan.
- **Calibrate the threshold.** Same as phase 2. Also record how many presets wash out to a flat non-white colour, to decide whether to widen this into a "flat image" check (low variation in pixel values, any colour) later. Not in scope now.
- Add the *Whiteout* checkbox, setting, collection, CLI flag, tests (washes out at 7 s and stops early, white flashes that recover, bright but detailed, washes out after the window ends), and docs.

---

## Phase 4: faded (as built)

Whiteout counts pixels above 0.92 luma, so it misses presets that are pale, dull, or a plain field of colour. Faded is a fourth check with its own blacklist folder (*Faded*, reason `faded`, CLI `--faded`). The name says what it catches, a pale or dull picture with the detail drained out, and avoids Layout's Washout Guards and the Whiteout check. It folds in the earlier "flat image" idea.

**Rule** (`cleave/preset_screening/faded.py`). A sampled frame is faded when its mean luma is at least *faded brightness* and its *contrast* is at most *faded contrast*. Contrast is the standard deviation of 16 px block means divided by the mean luma: block means keep fine linework from counting, and dividing by the mean judges a pale field and a mid-tone field alike. Colour is ignored, so a faded bright colour counts. A preset fails when at least *faded threshold* of its samples are faded, sampled at 10 fps from 5 s to 15 s (the whiteout window, so faded plus whiteout costs one run). It decides early both ways, like too dark. Whiteout comes before faded in `CHECK_REASONS`, so a fully white preset is filed as a whiteout (`apply_verdicts` keeps the first failure; the CLI dry run reports only that one too).

**Settings** (Presets > Screening > Faded): faded brightness 20-90% (step 5, default 45%), faded contrast 2-20% (step 1, default 8%), faded threshold 50-100% of the time (step 5, default 70%), and *Screen as you go: faded*. All three are in the faded `cache_key`.

**Why not plain contrast and a duration.** Measured at 720p on the GPU, 5-15 s, two runs each (identical): plain luma standard deviation puts *Flexi, Phat, Zylot + Eo.S - work with lines of code* (0.13) level with healthy *Rovastar - Sunflower Passion* (0.13) and *Geiss - Swirlie 4* (0.15), because of its grey linework. Relative block contrast separates them:

| Preset | Median mean luma | Median contrast | Share faded at 8% / 10% / 12% |
| --- | --- | --- | --- |
| Flexi, Phat, Zylot + Eo.S - work with lines of code | 0.90 | 0.068 | 0.53 / 1.0 / 1.0 (at 45% brightness; 8% caught it at 92% / 6% in the pack run) |
| Goody - Aurora Totalis | 0.70-0.78 | 0.017 | 0.99 / 1.0 / 1.0 |
| Rovastar - Solarized Space | 0.70 | 0.09 | 0.18 / 0.57 / 0.69 |
| Hexcollie, Flexi + Adam - Julian Sploosh | 0.55 | 0.097 | 0 / 0.74 / 1.0 |
| Rovastar - Sunflower Passion | 0.89 | 0.12-0.13 | 0.22 / 0.34 / 0.46 |
| shifter - brain coral | 0.99 | 0.009 | 0.90 (whiteout) |
| Controls (starfield sectors, Swirlie 4, Myriad Spirals, Ghast Entity, Tentacle Dreams, infused with the spiral, Dance Of The Planets) | | 0.30-3.4 | 0 |

Solarized Space flickers and is never faded for more than 2.6 s in a row, so a run-length duration could not reach it before Sunflower Passion (3 s runs); a share of the time can. The user's targets: the defaults catch Lines of code and Aurora Totalis; contrast 10% with threshold 50% adds Solarized Space and Julian Sploosh while Sunflower Passion stays out.

**Calibration** (the phase 3 sample: 500 Cream of the Crop presets, `random.Random(3).sample`, 720p, d3d12, three processes, all rendered). Failures by brightness / contrast / threshold: 45/8/80: 1; 45/8/70: 1; 45/8/50: 6; 45/10/80: 2; 45/10/50: 8; 45/12/60: 8; 45/15/50: 16; 45/20/50: 31. Brightness 30% or 45% made no difference; 60% caught nothing. The defaults catch only *Goody - Aurora Totalis* in the sample. At 50% the next in are *suksma - m-martin w-geiss wp-m c-m - sunny night fakeestate*, *phat_RippleNebula99h-EoS mod_mod6* (both whiteout-like), *$$$ Royal - Mashup (149)*, *placebo heal drift backfire ...*, and *Stahlregen & Aderrasi + EoS + Geiss + Unchained + Zylot - MashUp 8*; look at these in curation mode before trusting loose settings.

Milkdrop original pack (552), faded plus whiteout at defaults, dry run, 3 min 28 s on three checkers: faded catches *Flexi, Phat, Zylot + Eo.S - work with lines of code* (92%, 6%), *Fvese - Snowflake Like 2* (87%, 3%), *phat_2C-B6* (56%, 3%), and *shifter - brain coral (left brained)* (96%, 4%); *shifter - brain coral* is a whiteout.

**Threshold default 70%, not 80%.** *Goody - Aurora Totalis* is not deterministic: in eight separate renders its faded share was 1.0, 1.0, 1.0, 0.91, 0.84, 0.83, 0.83, and once 0 (a different, detailed render), and the pack run passed it at 80%. At 70% the borderline renders fail, and the Cream sample still has 1 failure. A render like the 0 run cannot be caught; the checker judges one run.

**Cost.** Faded shares the whiteout run and its 45 s timeout. A healthy preset passes once 31 samples are not faded (about 8 s of preset time at the default threshold). `estimate.py` starts faded at the whiteout default (2 s per preset, one checker); learned rates take over after a scan.

## Phase 1 as built

Phase 1 is implemented on `0.5.0`. Where it differs from the plan above:

- **Estimates sit in the dialog's info line**, one line per check plus a total, not in each checkbox label: form labels are fixed while the dialog is open, and the info line updates as the scope and boxes change.
- **Restore all** is on the reason folder's right-click menu in the preset browser and also on Delete, the way tag folders take F2 and Delete.
- **Review in curation mode** enters curation mode (through the unsaved-changes prompt) and opens the preset browser on the Blacklisted folder; entering curation from the View menu does not.
- **Progress** shows Checked, Preset, and Time left as labeled lines, which the dialog shortens to fit, so a long preset name never resizes it.
- **Vet on pick** splits each populate into a plan (picks and the pool each came from) and an apply (copy into the project). Generate keeps its edit open with `EditHistory.begin` until vetting finishes, then commits, so it stays one undo step. Role pools now leave out blacklisted presets.
- **A pass lifts a check's own mark.** When a re-check passes a preset that the same check blacklisted, the mark comes off without an exemption.
- **Backups (format 3)** carry `blacklist_reason`, `blacklist_detail`, and `check_exempt`. Verdicts are not backed up; they depend on the machine's libprojectM build.
- **Settings page.** The Checks group on *Settings > Preset Library* holds `vet_load_errors` and a Check presets button. Later phases add their vet rows there.

Measured on the dev machine (WSL2, libprojectM 4.2.0): 552 presets of the Milkdrop original pack in 32 s, about 0.06 s per preset for load errors including process overhead, with 11 failures (all per-frame or per-pixel code that does not compile). That is the provisional default in `estimate.py`.

## Phase 1.1 as built

Implemented without the measurement step; the user judges the speed-up by hand.

- **Shared queue through job lines.** The child reads a request line (checks, textures), then one preset line at a time until stdin closes. Each child slot in `CheckRun` is a lane thread that feeds its child the next preset from a shared queue, so a child stuck on timeouts never holds up the others. A crash or timeout fails that preset and replaces only that child. Callbacks still run on the thread that called `run()`.
- **How many.** `default_jobs()`: half the CPU cores, capped at `MAX_JOBS = 3`. Vet on pick uses `VET_JOBS = 2`. The CLI has `--jobs N`. No editor setting.
- **Startup failures.** A child that cannot start fails the scan while no child has ever started; after that, the lane retires and the others carry on. If every lane retires with presets left, the scan fails.
- **Estimates** need no speed-up model: learned rates are wall time per preset, so one parallel scan teaches the estimate. The provisional default is still a single-checker figure, so the first estimate errs long.
- Dev machine (WSL2), 636 presets of the projectM classic pack, load errors: 9 s with one checker, 4 s with three, same 4 failures.

## Phase 1.2 as built

Done as planned. Live load failures no longer reach the preset library; `drain_stem_layers_preset_failures` only toasts.

## Phase 2 as built

Implemented on `0.5.0`. Where it differs from the plan above:

- **99.9th percentile, not 99th.** At 320x180 a full-width 1-pixel line is 320 of 57,600 pixels (0.56%), under the top 1%, so the 99th percentile called it dark. The brightest ~58 pixels decide.
- **Full readback, brightest per block.** `glReadPixels` of the whole frame at each sample. The brightest level is the 99.9th percentile of 4x4 block maxima (`block_max`), so at 1280x720 it reads the same 320x180 grid as before and a 1-pixel line keeps its whole block. The analyser (`cleave/preset_screening/dark.py`) is pure numpy and decides early both ways: it passes after 8 lit samples and fails at the 63rd dark one.
- **Render checks only judge presets that load.** A job with a render check also runs the load-error check while that has no current verdict, and a preset whose current load-error verdict failed is skipped by render checks. A load failure, crash, or timeout in such a run is a load error (filed under Load errors even when that box was off), never too dark. The runner returns only the load-error verdict when a load fails.
- **Strictness** levels are 0.08 / 0.15 / 0.25 (lenient / normal / strict), in the too-dark `cache_key`, and passed to the child in the request line. The setting row shows the lowercase level.
- **Timeout budget** is `timeout_for(checks)`: 15 s plus 2x the longest render window (35 s with too dark).
- **Library overview** lists every check with marks, such as *240 (100 by you, 120 load errors, 20 too dark)*.

Measured on the dev machine (WSL2, libprojectM 4.2.0), Milkdrop original pack (552 presets, 11 load errors): too dark plus load errors in 330 s on one checker (0.6 s per preset, the `estimate.py` default) and 128 s on three. Dry-run failures: lenient 4, normal 5, strict 8. Normal and lenient catch presets that stay fully black; strict adds dim or flat ones (brightest 14-21%, such as *ORB - Acid Lamp*, flat grey with no black).

## Phase 3 as built

Implemented on `0.5.0`. Where it differs from the plan above:

- **A pass comes early too.** The analyser (`cleave/preset_screening/whiteout.py`) passes as soon as a 5 s washed-out run can no longer fit in the samples left, so a healthy preset passes at 10 s of preset time, not 15. It fails as soon as a run reaches 5 s.
- **Whiteout strictness** (lenient / normal / strict) is a setting like too dark strictness: the share of the frame brighter than 0.92 luma that makes it washed out, 0.95 / 0.90 / 0.85. It is in the whiteout `cache_key` and the request line. `CheckRun` now takes the check settings and derives both render thresholds from them.
- **Load failures, crashes, and timeouts** in a whiteout run are load errors, as for too dark. The timeout budget is 45 s with whiteout.
- **Luma, not white.** A blown-out saturated colour counts: bright yellow (255, 255, 80) has luma about 0.95. That is deliberate; a flat blown-out field is as unusable as white.

### Render size

The checker first rendered at 320x180. That made presets wash out that don't in the editor: *Rovastar - Sunflower Passion* is a flat yellow field from 0.5 s and *martin - starfield sectors* a white field from 1.5 s, both 99-100% above 0.92 luma, while in the editor both are detailed and only blow out for a frame or two. Many presets draw sprites, dots, and blur at fixed pixel sizes, so on a small canvas they cover more of the frame and their feedback builds to white. Frame rate (30 / 60) and audio level (0.3x / 1x) made no difference; size did:

| Render size | Sunflower Passion: longest run at 0.90 | starfield sectors: median share |
| --- | --- | --- |
| 320x180 | 10 s (fails) | 0.99 (fails) |
| 480x270 | 10 s (fails) | 0.95 (fails) |
| 640x360 | 8.7 s (fails) | 0.64 |
| 960x540 | 3.8 s | 0 |
| 1280x720 | 2.5 s | 0 |

Checks now render at **1280x720**, about the size presets are watched (`CHECK_WIDTH`, `CHECK_HEIGHT` in `checks.py`). Too dark keeps its 320x180 meaning through 4x4 block maxima (above). Both checks went to version 2, so stored verdicts are re-checked.

Milkdrop original pack (541 presets), too dark plus whiteout at normal, dry run: 1 whiteout (*shifter - brain coral*, white from 5 s, 100%) and 5 too dark (*BrainStain - re entry*, *BrainStain - Blackwidow*, *Rovastar & Zylot - Crystal Ball (Many Visions Mix)*, *raron - fourth state of Milkdrop 2*, *shifter - swarm*). At 320x180 and strict the same pack had 8 whiteouts; at 720p, measured directly over 5-15 s, 7 of those 8 have no 5 s run even at 0.85 (Sunflower Passion's longest is 2 s), and *shifter - brain coral* is still white throughout.

**WSL renders in software by default.** Mesa in WSL picks llvmpipe unless `GALLIUM_DRIVER=d3d12` is set, and the hidden check window inherits that. At 720p llvmpipe ran this pack for over 27 min without finishing; on the GPU (d3d12, RTX 5080) it took 3 min 29 s on three checkers, about 0.4 s per preset for both checks. Earlier timings in this plan were all on llvmpipe. Windows uses the GPU driver directly.

### Calibration

At 1280x720 on the GPU (d3d12, RTX 5080), libprojectM 4.2.0. 500 random presets from Cream of the Crop (`random.Random(3).sample` of the sorted file list), 30 s each with the test clip. One runner per process, three processes, as the checker runs. White share and the too-dark brightest level per sample at 10 fps. 496 rendered, 4 failed to load, none crashed or hung; about 6.5 s per preset for the full 30 s.

First 5 s washed-out run starting at or after 5 s, by share of the frame above 0.92 luma:

| Share of frame | Wash out within 30 s | Caught by a window ending at 10 / 15 / 20 / 25 / 30 s |
| --- | --- | --- |
| 0.99 | 0 | 0 / 0 / 0 / 0 / 0 |
| 0.95 | 2 | 0 / 0 / 0 / 1 / 2 |
| 0.90 | 3 | 0 / 2 / 2 / 2 / 3 |
| 0.85 | 4 | 1 / 3 / 3 / 3 / 4 |
| 0.80 | 5 | 2 / 4 / 4 / 4 / 5 |
| 0.75 | 6 | 3 / 4 / 5 / 5 / 6 |

Through the analyser itself (15 s window): lenient 0, normal 2 (*Isosceles mashup11*, *phat_RippleNebula99h-EoS mod_mod6*), strict 3 (adds *EoS - heater core C_Phat's_class + sparks_mix - mash0000 - flaring colored zebra gum*). At 320x180 the first calibration found 7 at 0.90 within 30 s; most of those were the small-canvas washout described under *Render size*.

- **The window stays at 15 s.** Both presets that wash out at 0.90 and stay that way (white for 78-82% of 5-30 s, median share 0.94-0.97) start by 6 s. The one that starts later (*suksma - m-martin w-geiss wp-m c-m - traversing attometers of spinfoam*, 24.6 s) is white 30% of the time.
- **The levels stay at 0.95 / 0.90 / 0.85.** Looked at in renders: *Isosceles mashup11* is white with coloured edges, *phat_RippleNebula99h* blows out to white and pale yellow, and *heater core ... zebra gum* is a magenta figure on a white field (about 85% white). That matches lenient (fully white only; nothing in this sample), normal (almost all white), and strict (white with a little detail). Below 0.85, presets with bright phases start to count: *Beat it up AdamFX REMIX 2 ...* (0.80 from 5 s) is lines on black in a separate render.
- **Not deterministic.** Separate renders of the same preset can differ a lot: *traversing attometers* was white from 6 s in a separate render and *phat_RippleNebula99h* was mid green at 12 s. Presets that use `rand()` can land either way; the checker judges one run.
- **Flat non-white** (largest per-channel standard deviation under 0.03, mean luma 0.1-0.9, for 5 s): 1 of 496, *Goody - Aurora Totalis* (mean luma 0.88). Now covered by the faded check (phase 4).
- **Too dark at 720p** (same sample, 3-10 s): lenient 3, normal 7, strict 13 of 496. The dimmest are near-black (*213*, *martin - mandelbox explorer - high speed demo version (LamersAss Remix)*, *suksma - thoughtless slaughter of spasm rendered distortion*); strict adds dim but readable ones at 0.16-0.21 (*shifter - ice ripples*, *Serge + Jc - Neon Star Formation003*, *Flexi - shader circus [02 yep, there we go]*). Worth looking at in curation mode before trusting strict.
- **Murky stays at 0.35.** Rerun of the same sample on the GPU (d3d12, RTX 5080), the brightest level per sample over 3-10 s, 494 rendered. Failures at a 90% threshold by visible level: 0.08: 3, 0.15: 6, 0.25: 11, 0.30: 15, 0.35: 19, 0.40: 23, 0.45: 25, 0.50: 31 (one render each, so a few presets move between runs; the first calibration had 3 / 7 / 13). Frames at 4, 6, and 9 s of what each level adds over dim:
  - 0.30 adds *Stahlregen + Flexi - dots (layered) ...* (dull olive field fading to dark green), *suksma - sleightly* (near black with faint streaks), *213* (black in this run), and *LuxXx - My Soul i* (vivid blue and magenta).
  - 0.35 adds *LuxXx - Satan likes Viz Too! I* (dim blue and yellow glows on black), *271 nz+ m3* (dim purple haze), *suksma - barium titanate --- Isosceles edit01* (faint purple on black), and *suksma - kinky loadbear* (near black with faint lines).
  - 0.40 adds *169* (dim purple lines on dark blue), *Serge + Jc - Neon Star Formation001* (dull, readable), and two vivid blue presets, *Stahlregen & Flexi + Geiss + ORB - Spotted Blob_1 ...* and *Rovastar - Kronos' Twisted Spawn*. 0.45 adds a bright blue landscape (*... the drain to heaven ...*).
  - So murky catches muddy presets (faint glows and trails, dull dark colour fields), not low contrast as such, and 7 of its 8 additions are that. The miss is the cost of Rec. 709 luma: saturated blue (luma weight 0.07) reads dim, and above 0.35 vivid blue presets make up half of what each step adds. The help now says this. Judging by the brightest channel instead of luma would drop the blue misses at every level; not done, since it changes all four levels.

## Open items

- The shader-error rule waits on the phase 1 survey.
- The phase 2 levels (0.08 / 0.15 / 0.25) were set at 320x180 on one 552-preset pack. The 720p calibration gives their Cream of the Crop counts (3 / 7 / 13 of 496); look at presets near each cut in curation mode, especially line-on-black presets at strict. The phase 3 levels (0.95 / 0.90 / 0.85) and the 15 s window held up at 720p; look at presets near each cut in curation mode too.
- The parallel default (3) is unmeasured on Windows; revisit if the frozen build shows little gain or high memory.
- Per-preset costs for the estimates: the defaults (0.06 s load errors, 0.6 s too dark, 2 s whiteout, one checker) were measured at 320x180 on llvmpipe; at 720p on a GPU the pack ran at about 0.4 s per preset on three checkers, so re-measure one checker at 720p; the frozen Windows build is still to measure. Learned rates in the user config cover the gap on each machine.
- **Unstable feedback presets can disagree with the editor.** *shifter - swarm.milk* (Milkdrop original) fails too dark: in the checker it shows a faint smear at 1 s and is pure black from 3 s to 30 s at every size (320x180 to 1920x1080), clock start, frame rate (30 / 60), audio level (silent, test clip, 3x), and after a bright preset (hard cut or smooth). In the editor (curation mode, one layer, full mix) it is a dull full-screen colour field that flickers fast. It draws only textured shapes (copies of the last frame) and a faint hue-cycling outer border (0.5% wide, alpha 0.05), with decay 1.0, zoom -0.98, and brighten + darken + solarize all on, so black is a fixed point it cannot leave, and whether the border seed builds up or dies away depends on small differences. Blacklisting it is right (it is unusable either way), but in the editor it is a flat image, not a dark one. The flat check (phase 4) does not help here, since the checker sees black, not the editor's flat field; if more presets behave like this, try the checker with the project's own full mix in place of the test clip.
