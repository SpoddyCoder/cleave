# Equalizer and scope presets plan

Add 12 equalizers and 4 oscilloscopes to the [cleave-presets](https://github.com/SpoddyCoder/cleave-presets) pack, which has 7 displays today. About half are clean, classic displays; the rest feed the spectrum or waveform into Milkdrop-style motion.

**Status:** done. All 16 presets are built and pass the off-screen checks. They are pushed to cleave-presets and tagged `utility` in the library. The shipped favourites, preset traits, changelog, and user guide include them.

## What we have

| Kind | Presets |
| --- | --- |
| Bars | LED Bars, Logo Bars, Logo Bars Full |
| Circle | Radial Spectrum |
| History | Waterfall |
| Scope | Oscilloscope, Vectorscope |

Missing: a smooth curve, stereo, needle meters, anything in 3D, anything built from shapes, and anything with feedback motion. Bars mirrored about the centre are already covered by Logo Bars Full. The shipped favourites tag seven presets from other packs the same way, including Krash - Digital Flame, so a flame equalizer is left out.

## New equalizers

### Clean

| # | Name | What it shows | How |
| --- | --- | --- | --- |
| 1 | Analyzer Curve | The studio plug-in look: a smooth filled curve with a thin peak line that hangs above it | Data row, curve drawn in the comp shader |
| 2 | Mirror Floor | 64 thin rainbow bars standing on a glossy floor, with a fading reflection | Data row, comp shader |
| 3 | Stereo Bars | Left channel grows left and right channel grows right from a centre spine, bass at the bottom | Data row, left bands then right bands |
| 4 | VU Meters | Two analogue needle meters, left and right, with needle inertia and a peak lamp | Needles as springs in per-frame code, faces in the comp shader |
| 5 | Bubble Bands | 24 glowing discs, one per band, that swell and bob with their level | Data row, comp shader. projectM squashes custom shapes in tall frames |

### 3D

| # | Name | What it shows | How |
| --- | --- | --- | --- |
| 6 | Ridgeline | Stacked white lines receding up the frame, each hiding those behind (the pulsar plot look) | History texture, about 40 rows tested front to back |
| 7 | Neon Terrain | A wireframe landscape made of the spectrum, rolling toward the viewer under a horizon glow | History texture, perspective in the comp shader |
| 8 | City Blocks | An isometric grid of 8 x 8 towers, one per band, lit on three faces | Data row, short ray march |

### Milkdrop motion

| # | Name | What it shows | How |
| --- | --- | --- | --- |
| 9 | Spectrum Tunnel | A ring coloured by the spectrum that streams outward, so the last few seconds fill the frame as a tunnel | History texture, wrapped into a tunnel in the comp shader |
| 10 | Mandala | The spectrum folded into petals that rotate slowly and leave echoes | Data row, petals drawn in the shaders, feedback with slow zoom and rotation |
| 11 | Ink Spectrum | Each band releases coloured ink from the bottom, which curls upward and thins out | Data row as the source, swirling noise in the warp shader |
| 12 | Aurora | Hanging curtains of light, each fold brightened by its band | Data row, vertical smear in the warp shader |

## New oscilloscopes

| # | Name | What it shows | How |
| --- | --- | --- | --- |
| 13 | Radial Scope | The waveform wrapped round a circle, with rings echoing outward | Custom wave, feedback zoom. Blend the last samples into the first to hide the join |
| 14 | Three Band Scope | Bass, mid, and treble as three separate coloured traces | One-pole filters in per-point code, one custom wave per band |
| 15 | Silk Ribbons | Four waveform strands that drift and leave soft, folding trails | Four custom waves, flowing warp |
| 16 | Lightning Scope | The waveform as a branching electric arc that flares on kicks | Custom waves plus noise offset, blur glow in the comp shader |

## Shared techniques

The current presets pack 32 bands into `q1` to `q32`, which uses every `q` variable. Two other routes avoid that limit:

- **Data row.** A custom wave draws the band levels as coloured pixels along one edge of the main texture, and the comp shader reads them there. Waves draw after the warp and before the comp shader, so there is no added delay. Waterfall already draws such a row. The comp shader must crop it out.
- **History texture.** Scroll the data row each frame, as Waterfall does, and the main texture holds the recent past. Ridgeline and Neon Terrain draw from it rather than showing it.

Known limits:

- Audio detail is 480 waveform samples and 512 bins, with real detail of about 90 Hz. More than 64 bands adds nothing, and neighbouring bass bands need interpolation.
- A normal render holds 8 bits per channel, so history heights have 256 steps. Smooth between samples, or stairs may show at 4K.
- There are 4 custom waves of up to 512 points and 4 custom shapes per preset.
- A resize clears the feedback buffers. History must refill from empty without a flash.

## Rules for every preset

- Black background, no textures, projectM 4.2 or newer, and the conventions in the pack's `AUTHORING.md`: motion timed by `time`, levels that follow the recent peak, silence stays empty.
- A mono stem must look intended. Stereo Bars becomes symmetrical, and VU Meters moves both needles together.
- Correct shape in wide, square, and tall frames, since placed layers can be any shape.
- Readable at 1280x720 and in a small placed box. Lines scale with the frame, with a minimum of about one pixel.
- Feedback presets settle at a steady brightness on loud music and fade to black in silence.

## Checks

A throwaway script renders each preset off screen through `cleave/projectm.py`, reusing the setup in [runner.py](../../../cleave/preset_screening/runner.py). It must cover:

1. No load, compile, or shader errors.
2. A contact sheet of stills with the test clip, silence, and a mono version.
3. A tone sweep, to confirm that bands light in order from bass to treble.
4. Sizes 1280x720, 1920x1080, 480x270, 720x720, and 720x1280.
5. The same clip at 30 and 60 fps, to compare speed.
6. Frame time against LED Bars. City Blocks, Ridgeline, and Neon Terrain are the ones to watch.

Stills cannot judge motion, so each batch also needs a look in the editor by the author.

## Order

Each batch is one commit in cleave-presets, and you review it before the next starts.

1. **Clean:** 1 to 5. Proves the data row.
2. **Scopes:** 13 to 16.
3. **Motion:** 9 to 12.
4. **3D:** 6 to 8. Proves the history texture. Most work and most risk, so last.

Any preset that looks weak is dropped, not shipped. 10 good equalizers is the floor.

## Shipping

Fresh installs download the pack from its `main` branch, so a push there is live at once. Push only finished batches.

Editing a preset changes its hash and drops its favourite and tags, so do these steps once the designs are final:

1. Add the presets to the pack's `README.md`, and the two shared techniques to `AUTHORING.md`.
2. In your library, find them with Presets > Check for new presets, then favourite them and tag them `utility`. Done.
3. Run the `ship-favourites` skill, then `scripts/measure_preset_traits.py` with `--ship`.
4. In this repo, update the counts and names in [CHANGELOG.md](../../../CHANGELOG.md) (the pack and Import Cleave favourites bullets) and the Cleave's own presets section of the [user guide](../../user-guide/README.md).

## Decisions

- **Folders.** `Spectrum and Meters/` for clear readouts, `Scopes/` for anything drawn from the waveform, and `Scenes/` for spectrum-driven pictures that can carry the frame.
- **Tag.** All of them are tagged `utility`, along with the similar presets from other packs. The name leaves room for other useful presets that are not music displays.
