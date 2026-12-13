# Roadmap

Aspirational ideas. Not scheduled; revisit when the core workflow feels solid.


## Linux AppImage

Ship the Windows product on Linux as an AppImage: one binary with CPU stem split plus play and render, attached to the tagged Release next to the Windows zip and setup exe. The source checkout in [README.md](../../README.md) stays the development path.

- Build on the oldest Ubuntu LTS you intend to support, so a newer glibc does not strand users.
- Reuse the relocatable Windows freeze ([releases/windows-freeze.md](releases/windows-freeze.md)): the same spec shape, libprojectM `.so` files beside the executable, and XDG data dirs ([cleave/paths.py](../../cleave/paths.py)). Do not add a third path scheme.
- FFmpeg: bundle a sidecar, or depend on the distro package and fail clearly in the window when it is missing.
- CI: a freeze job next to the Windows job in [release.yml](../../.github/workflows/release.yml) on `ubuntu-latest` (standard runner, no larger runners), uploading with `gh release upload`. Hosted runners cannot check compositing; keep a short manual GPU checklist.
- Decide later: a `.deb` as well, and whether the CUDA extra applies on Linux.

Done when a tag attaches the AppImage and the README has a short Linux install note.

## macOS app

A `.app` in a `.dmg`, Apple Silicon first (Intel only if users ask), with the same product as Windows and Linux. Expensive: notarization and code signing need an Apple Developer account, and OpenGL is deprecated on macOS (it still works, but a future macOS could drop it). Worth doing only when Mac users ask for it.

- libprojectM `.dylib` files inside the bundle; FFmpeg bundled, or a clear failure in the window when missing.
- Data in Application Support, following the same tree as the other platforms ([cleave/paths.py](../../cleave/paths.py)).
- CI on `macos-latest` (standard runner), notarized in the job, uploaded to the Release.
- Decide later: universal2 or separate builds, and a Homebrew cask.

## Windows code signing

The setup exe and `cleave.exe` are unsigned, so Windows SmartScreen warns on first run ("Windows protected your PC") and some antivirus tools flag the download. Sign both in the freeze job ([windows-freeze.yml](../../.github/workflows/windows-freeze.yml)) with `signtool` and a timestamp server. Options: an OV/EV certificate on a cloud HSM (a certificate's private key can no longer live in a plain file), Azure Trusted Signing, or SignPath's free plan for open-source projects. Keep secrets in repository secrets, sign only on tag builds, and add a step that checks the signature. Note in the README that a new certificate takes time to build SmartScreen reputation.

## Nuitka freeze

Windows ships with PyInstaller ([releases/windows-freeze.md](releases/windows-freeze.md)). Nuitka might give faster startup and a smaller native binary. Same onedir layout, sidecars, and data dirs; only worth trying if startup time becomes a complaint.

## Edit: Undo and Copy / Paste

Undo and Redo today (`Ctrl+Z` / `Ctrl+Y`, `TimelineHistory`) cover only Generate timeline, Reset timeline, Snap cues, and Set cut type on cues, and turn off after any hand edit to a cue. Extend the Edit menu to a general session history:

- Undo / Redo for inspector value edits, cue edits, layer add / delete / reorder, preset list changes, and song markers, with menu labels naming what each step undoes.
- Copy / Cut / Paste for cues (single and multi-select), layer settings between layers, and single values (the inspector context menu's Copy value / Paste value).
- Reset to default on value rows, which needs a per-row default reader on `RowSpec` from `cleave/config_schema/`.

## AI-assisted visual authoring

Let agents create and refine visualisations from Cleave's existing data (signals, markers, timeline generators, layer YAML) instead of hand-editing every cue. Headless tool layer first; MCP for IDE users; optional in-editor prompt later for frozen Windows (editor-first, same mutations as the panel).

Plan: [plans/ai-integration-proposal.md](plans/ai-integration-proposal.md).

## Timeline richer cue types

Extend cues beyond visibility toggles so timeline events can control more layer and render parameters.

## Preset reactivity fingerprints

Classify presets by how they **respond** to audio, not only by how they look, then cast presets to the stem driving that slot. A preset that erupts on kick drums is a great drums layer and a dead bass bed; a static luma histogram cannot tell those apart.

From [plans-completed/improved-timeline-presets.md](plans-completed/improved-timeline-presets.md). Ship fingerprints first, then automatic casting.

### Intent

- Stop three dense presets from lighting at once under screen (or any) blend.
- Make `preset_switching: timeline` content-aware instead of a shuffled bag.
- Know which presets can sit at low opacity as a bed without looking inert (needs a motion floor, not a brightness average).
- Reuse curation (library favourites) rather than asking users to tag files.
- Fill the library's role collections from fingerprints instead of hand curation; extend the generative arranger with automatic blend/role assignment on Apply.

### Design sketch

Classify each preset by how it responds to audio (silence, bass, transients, sustained tone) into a small vector: bass response, transient response, motion floor under silence, brightness, screen coverage, busyness. Derive pools from that vector, favourites first, then directory:

| Role | Vector signature | Casting rule |
| --- | --- | --- |
| Bed | low busyness, non-zero motion floor, mostly black | bass or other foundation slots |
| Pulse | high transient response, mid coverage | drums slots |
| Lead | high busyness or brightness | at most one hot at a time |
| Accent | short bright bursts, high delta | chorus hits, marker edges |

Cast on each on-transition in [cleave/viz/preset_switching.py](../../cleave/viz/preset_switching.py) through the cue `role` field: when set, index `role_rotations[role]` by per-role occurrence; when unset or the pool is empty, use the main rotation.

Timeline rotation advance already keys off committed on-transitions.

Optional: CLIP or similar embeddings on short clips if heuristics mislabel calm versus chaotic too often.

### User effort

Curate favourites once. Casting is automatic on Apply and playback.

## Reprise and auto form

Detect song form automatically, and when the song repeats, bring back the **same** arrangement: same cast, same milk files, same blend plan, with one thing escalated. Recognition is what makes a video read as composed; random-but-musical still reads as random.

From [plans-completed/improved-timeline-presets.md](plans-completed/improved-timeline-presets.md). Can ship in halves: suggested markers first (useful alone), cluster reprise second.

### Intent

- Close the structure gap without asking the user to drop every marker by hand.
- Give section-scale drama (breakdown solo, chorus lift) that bar-only partitioning cannot invent.
- Make the visuals have motifs at song scale, not only at phrase scale.

### Design sketch

1. At analyse time in [cleave/extract.py](../../cleave/extract.py) and [cleave/analyse.py](../../cleave/analyse.py), compute a beat-synchronous self-similarity matrix from chroma plus MFCC (librosa, no new heavy dependency), and write segment boundaries plus similarity cluster ids into `signals.json` (schema version bump).
2. Boundaries become **suggested song markers**, shown as today's red ticks and saved to `project.yaml` under the same deferred-write model as [plans-completed/song-markers.md](plans-completed/song-markers.md). The user corrects a few if needed.
3. `compose_timeline` generates one arrangement **per cluster**, not per section, and replays it at each recurrence with a deterministic variation seeded by occurrence index: add a layer, raise the lead, tighten switch rate.
4. Non-repeating material (bridge, breakdown) is identifiable precisely because it is unlike everything else in the matrix, so it gets the contrast treatment: solo one stem, or cut to black and re-enter on the next bar.
5. Suggested markers carry section types where the matrix supports one. The types and what each does to the arrangement live in [cleave/timeline_presets/sections.py](../../cleave/timeline_presets/sections.py).
6. Hard walls, soft latch, and exclusive marker claiming stay as today; auto markers simply feed the same walls.

### Libraries

librosa first (chroma, MFCC, `segment.recurrence_matrix`, `agglomerative`). Escalate only if that misfires: [all-in-one](https://github.com/mir-aidj/all-in-one) (structure plus beats), [msaf](https://github.com/urinieto/msaf), or Essentia. Prefer one analyse-time dependency writing into the existing marker list rather than a parallel timeline format.

### User effort

Run `separate`, glance at suggested markers, Apply. Manual drop remains for stubborn tracks.

## MIDI out

Emit MIDI notes or CC from drum onsets (and other signals in `signals.json`) to drive hardware lighting, drum pads, or synths during playback or export.

## projectM audio gain

Cleave multiplies PCM by the layer's audio gain in [cleave/projectm.py](../../cleave/projectm.py) `feed_pcm` (default 1.0). That is intentional: after projectM's 2023 audio rewrite ([69d2134](https://github.com/projectM-visualizer/projectm/commit/69d2134fa2c39901eb354eac546c09e1be5c794b)), `projectm_set_beat_sensitivity` became a store-only stub, so Cleave does not call it. Older projectM applied sensitivity as a PCM scale via `BeatDetect::GetPCMScale()` (see [issue #161](https://github.com/projectM-visualizer/projectm/issues/161)); Cleave recreates that outside the library so presets stay reactive.

Side effect: louder PCM also affects hard-cut detection, so audio gain is not fully independent of hard-cut sensitivity.

Because `bass` / `mid` / `treb` are relative to each band's long-term average (`m_current / m_longAverage` in libprojectM `Audio/Loudness.cpp`), a constant gain mostly cancels out of them. Gain still matters: it scales waveforms, custom waves, and spectrum arrays directly, and lifts a quiet stem's long average above the 0.001 floor where the value snaps to 1.0 and the preset idles. The multiply is linear with no clamp; libprojectM's float input (`PCM::AddToBuffer`) only scales by 128, so samples above +/-1 pass through and waveforms just grow. Keep it linear: no clamp, soft knee, or compression.

Stems lose the full-mix behaviour presets expect (empty bands, and spikes on re-entry after silence). Per-layer gain and mix blend on the Mixer cover this in practice, so there is no separate reactivity control, per-stem loudness normalisation, or silence gate.

## Named hardcut profiles

Inspired by [MilkDrop3](https://github.com/milkdrop2077/MilkDrop3) hardcut modes: named profiles (bass/treb thresholds, minimum delay, load-next vs inject-effect) instead of only continuous `hard_cut_sensitivity`. Would sit beside existing projectM preset switching and stem-driven hard cuts.

## Ducking where layers overlap

Turn down only the pixels where several stacked layers are bright at once, instead of dimming whole layers as the visual limiter does. A layer on its own keeps full strength; overlaps are reined in.

From [plans-completed/colour-preserving-compositing-proposal.md](plans-completed/colour-preserving-compositing-proposal.md), piece 2. Piece 1 shipped as the `colour` blend mode.

### Design sketch

- At each pixel, sum how bright each layer is there (its lightness times its opacity). Where the sum passes a threshold, scale each layer's contribution down so the sum lands near the threshold. Below the threshold nothing changes.
- Weight the cut by clip role, as the limiter does, so a bed gives way before a lead. Start with the limiter's role weights.
- Soft knee, and a little blur on the weight (a low-resolution weight map, as `GlMaskedCompositor` uses for its regions), so hard per-pixel ducking does not draw halos where one layer's edge crosses another.
- With overlaps handled per pixel, the visual limiter can fall back to a safety net, or meter only what the ducking leaves.

### Prerequisite: one-pass stack shader

Ducking needs every layer at the same pixel, so it belongs in a one-pass shader that samples every `StemLayer.fbo` texture at once (as the masked compositor reads a `sampler2DArray` for split). Today `GlCompositor.composite` draws layers one at a time with fixed-function blending, and the `colour` mode is a pairwise ping-pong pass (`GlPostProcess.apply_colour_blend`). The one-pass shader would:

- Reproduce every blend mode in z-order, so projects can mix modes, and retire the fixed-function stack draw (split stays on the masked compositor).
- Give `colour` exact N-way weighting instead of pairwise.
- Apply opacity, the limiter's gain, hue tint, and beat flash per layer before the combine, and work in float (RGBA16F while the guards are on), with the gamut fit at the end.

### Open questions

- Settings: threshold, knee, and role weighting; which are user-facing.
- F3 frame time at 1080p with eight layers, against today's path.
- Retuning the Washout Guards once overlaps are ducked.

### Verify

- GPU integration test: overlap ducking leaves non-overlapping pixels untouched.
- NumPy reference matched against the GPU within a couple of 8-bit steps.
- On a busy project: washout share at equal mean light, and stills side by side.

## Geometric transition wipes

Layer-local wipe shaders (plasma, checkerboard, curtain, and similar) when a layer changes preset, beyond projectM's soft crossfade. Implement in the OpenGL compositor during A-to-B preset changes. Reuse the split-mask shader library ([cleave/gl_masked_compositor.py](../../cleave/gl_masked_compositor.py), [cleave/split_mask.py](../../cleave/split_mask.py)); same generators, different trigger (preset change on one layer vs territory layout across the stack). See [plans-completed/pattern-mask.md](plans-completed/pattern-mask.md).

## Preset rotation history

Never-repeat (or short cooldown) in shuffle/random rotation, plus a "previous preset" step for browsing. Small UX win for long live sessions and offline renders.

## Split layout follow-ups

Core v1 is shipped: shader composite, five patterns (strips, bars, radial, checker, plasma), feather, seed, Generate's `split` mode, and slot-set transition wipes. The Layout picks stack or split, and every split setting sits on its Regions page. See [plans-completed/pattern-mask.md](plans-completed/pattern-mask.md).

### Dynamic masks

- Per-phrase pattern variation via conductor (pattern type and density as cue properties).
- Timeline automation of pattern type.
- Audio-reactive region weights from per-stem energy envelopes.

### Layout and mapping

- Explicit stem-role mapping (which region family the mix owns).
- Layer order control (visible stack order vs mix special-case).
- Radial mix-in-center option.

### Mixed membership

Let some layers join the split while others stay stacked on top of (or under) the split region. Each layer gets a "split member" flag; members composite as one group, and non-members keep blend mode, opacity, and fades. Two ways to surface it, same model underneath:

- **Under Layout:** one child row per layer, in z-order, with a member toggle (and possibly a share weight or fixed order).
- **Under Layers:** the masked group becomes an entry in the layer stack, with its own Compositing rows.

Timeline preset generation:

- Retire `timeline.preset.mode` (`stack` / `split`). Generate reads membership: members go to the split arranger (short sections, swaps, recasts), non-members to the stack arranger (longer arcs, fades).
- The two arrangers share one conductor and one overall visible-layer budget, so builds do not stack a full mask plus every overlay, and quiet passages do not go empty.
- Cue semantics differ by membership: members are effectively on/off with `MaskTransition` wipes (cue blend is forced to `screen`), overlays keep level, blend, and hard/soft fades. The cue inspector rows follow membership, so membership joins the structure signature.
- Changing membership after Generate leaves cues shaped for the other arranger; a toast could suggest regenerating.

Compositing wrinkles:

- **Group position in z-order** is the main design decision: lowest member, forced contiguous members, or the group as its own stack entry. Non-contiguous members are otherwise ambiguous.
- Two-pass composite: masked compositor into an intermediate FBO, then `GlCompositor` blends the group with the overlays. One extra full-res target and pass; `LayerCompositeRequest` gains a group concept. Live and offline share it through `LayerFramePipeline.composite`.
- Everything that counts layers must count members only: density ("segments per active layer"), `active_slots`, weight and texture array sizing, transition peek/commit, and `_split_live_slots` render culling.
- Edge cases: zero members (mask is a no-op; show the row disabled), one member (full frame), solo on an overlay while the group is masked.
- Hiding per-layer blend and opacity rows becomes per member (structure signature plus a `test_structure_signature_invalidates_on_*` test).
- Persistence: new per-layer field through `persisted_session_payload`; `EditHistory` layout snapshot includes membership. Default every layer to member so existing projects render unchanged.
- Hard composite (feather 0%) still ignores blend, hue, and flash inside the group only; help text must say so.

Open questions: where the group sits in the stack; whether membership is timeline-automatable (start static per project); whether the group gets its own opacity and fades.

### Polish

- Tie Settings preview quality to mask generation resolution (full for `full-quality`, scaled for `balanced` / `performance` / `ultra-performance`; offline render stays full-res).
- Cache transition weight fields on mask param changes so layer visibility toggles reuse ready old/target weights when type/density/seed are unchanged.
- Weight-field morphs still generate at 1/4 content resolution during transitions; consider aligning with preview quality after settle.

## Web / browser port

Port playback and compositing to the browser. `signals.json` is already portable JSON; [Butterchurn](https://github.com/jberg/butterchurn) is a JS Milkdrop renderer that could replace libprojectM for a shareable viewer.

## Deeper stem separation with Demucs

Cleave splits into four stems (drums, bass, vocals, other) or, per project, six (adding guitar and piano with `htdemucs_6s`). Demucs can do more if you want finer control later.

**What is possible today (no new research required):**

| Capability | How | Cleave use |
| --- | --- | --- |
| Four-stem split | `htdemucs` | Default; one Milkdrop layer per stem |
| Six-stem split | `htdemucs_6s` model adds **guitar** and **piano** | Shipped: per-project choice, six default layers |
| Two-stem mode | `--two-stems=vocals` (or drums, etc.) | Quick vocal isolation pass; less useful when running a full multi-layer stack |
| Re-run on a stem | Separate `drums.wav` again with a different model | Experimental; quality varies; not a built-in kick/snare/hihat mode |

**Kick / snare / hihat:** HTDemucs does **not** ship a first-class drum-kit split. Getting individual drum pieces usually means either (a) running a specialised percussion model on the drum stem, (b) classical onset/spectral heuristics on `drums.wav`, or (c) a custom fine-tuned separator. All are feasible side projects but not drop-in Demucs flags.

**Other directions worth knowing about:**

- **Fine-tuned models** (`htdemucs_ft`): somewhat less bleed on dense mixes at about four times the separation time. Not offered: projectM reacts to band energy and beats, which the bleed barely moves.
- **GPU batching**: faster turnaround when separating many tracks before a visual session.
- **Shorter clips**: Demucs on full albums is slow; chunking or stem caching (already partially there via skip-if-exists) scales better for catalogue work.
- **Live-ish separation**: sliding-window Demucs on a ring buffer (high latency, heavy CPU/GPU) could feed stems to Cleave in near real time; see also MIDI out for lower-latency drum triggers without full re-separation.

None of the above is required for the current editor (default four layers, up to eight). Pick one when a concrete creative need shows up (e.g. guitar gets its own preset stack, or drum layers need independent bloom).
