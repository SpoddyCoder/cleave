# HDR render plan

To-do 4 (HDR output), part 1: 10-bit and HDR offline renders. The HDR window is part 2, a separate spike (see the end).

## Goal

Project > Settings > Render and the Render dialog offer an **output format**. Beside today's 8-bit H.264 MP4 it can write 10-bit SDR, HDR10 (PQ), HLG, and ProRes. On the HDR formats the headroom the 16-bit pipeline already keeps above 1.0 reaches the file as real highlights instead of being squeezed by the SDR display transform.

## Today

- Every buffer is `RGBA16F` (`gl_color_format.render_color_format`), unless the machine or the setting falls back to `RGBA8`.
- `finish_content_frame` (`cleave/viz/frame_finish.py`): display transform (a fixed highlight rolloff, `DISPLAY_TRANSFORM_*` in `post_fx.py`) -> guards -> limiter sample -> mirror, bloom, colour -> fade -> 8-bit output dither (`OUTPUT_DITHER_STEP = 1/255`) -> overlay cards -> `present_content`.
- `render.py` reads the window back with `compositor.read_rgba_frame()` (default framebuffer, `GL_UNSIGNED_BYTE`), pipes `rgba` rawvideo to FFmpeg, and encodes `libx264` `yuv420p` (`-preset veryslow` at high quality) with AAC into `.mp4`.
- `render.fps` and `render.quality` live in `project.yaml` (`config_schema/project_render.py`), with rows in `row_specs/project.py` and Render dialog fields in `project_render_controls.py`.

## Output formats

One curated choice, so no impossible pairs (such as H.264 HDR) can be picked:

| `render.format` | Label | Encoder | Container | Transfer / primaries |
|---|---|---|---|---|
| `sdr` (default) | SDR (H.264) | `libx264` `yuv420p` | `.mp4` | BT.709 |
| `sdr10` | SDR 10-bit (HEVC) | `libx265` `main10` `yuv420p10le` | `.mp4` | BT.709 |
| `hdr10` | HDR10 (HEVC, PQ) | `libx265` `main10` `yuv420p10le` + HDR10 metadata | `.mp4` | SMPTE 2084 / BT.2020 |
| `hlg` | HLG (HEVC) | `libx265` `main10` `yuv420p10le` | `.mp4` | ARIB STD-B67 / BT.2020 |
| `prores` | ProRes 422 HQ (10-bit) | `prores_ks -profile:v 3` `yuv422p10le` | `.mov` | BT.709 (SDR) |

- `render.quality` still applies: `high` maps to `-preset slow` for x265, while `prores_ks` ignores it. The quality row help then says what it does per format.
- HDR10 metadata through `-x265-params`: `colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:hdr10=1:master-display=...:max-cll=<peak>,<fall>`. Mastering display is BT.2020 primaries, D65, `L(<peak*10000>,1)`. MaxCLL is the peak setting. MaxFALL is measured as the brightest frame-average light level during the render, but x265 needs it up front, so start with an estimate (`peak / 4`) and record the measured value in the success message. Revisit only if players care.
- Tag colour on the output too: `-color_primaries`, `-color_trc`, `-colorspace`, `-color_range tv`.
- ProRes stays SDR: it is for editing workflows (10-bit, no banding), not HDR delivery. Leave HDR ProRes out unless asked.

## HDR settings

Two more rows, shown only when the format is `hdr10` or `hlg`:

- **peak brightness**, in nits. Default 1000, range 400-4000, step 100 (large 500). This is the brightest highlight the grade will reach.
- **SDR white**, in nits. Default 203 (BT.2408 reference white), range 100-300, step 1 (large 10). This is where today's 1.0 lands.

Both persist in `project.yaml` under `render:` (`hdr_peak_nits`, `sdr_white_nits`). The Render dialog shows them under the same rule and can change them for one render, like fps and quality.

## Pipeline

All of this is offline only. Live play and stills are unchanged: the window stays SDR, and stills stay 8-bit PNG.

1. **Output transform choice.** `finish_content_frame` takes an `output: OutputEncoding` (from `render.format`; live play always passes SDR).
   - SDR and `sdr10`/`prores`: today's display transform, unchanged.
   - `hdr10`/`hlg`: swap the first pass for an HDR display transform. It is the same rolloff shader, with threshold and ceiling scaled by `peak / sdr_white`, so values up to the HDR peak pass and only what lies beyond it is squeezed. It stays first in the chain, so the guards, limiter, and Post-FX keep their place.
2. **Guards and limiter.** They sample the frame after the display transform, which in HDR keeps values above 1. Check that `washout.py`'s luma and saturation measures clamp or saturate sensibly above 1, then compare limiter behaviour on two or three projects rendered SDR vs HDR. Recalibrate only if the HDR render trips it noticeably more often. No new rows.
3. **Overlay cards before the encode.** Keep the overlay composite where it is (into the content FBO). In HDR the card's 1.0 then sits at SDR white after the encode pass, which is what we want: text at paper white, not at peak.
4. **New HDR encode pass** (`GlPostProcess.apply_hdr_encode`) after the overlay composite, offline HDR only:
   `rgb_linear = signed_pow(max(rgb, 0), 2.2)` (the pipeline's display gamma, `DISPLAY_GAMMA`) -> `nits = rgb_linear * sdr_white` -> clamp to `peak` -> BT.709-to-BT.2020 matrix -> PQ (`nits / 10000`) or HLG (scene-referred: normalise so `peak` = 1.0, apply the HLG OETF; HLG system gamma is left to the display).
   Output into the same `RGBA16F` content texture, values in 0..1.
5. **Output dither.** Keep the pass and make the step depend on the format: `1/255` for `sdr`, `1/1023` for every 10-bit format. In HDR the dither moves after the encode pass, so it dithers code values rather than linear light. Order for HDR: ... fade -> overlay -> HDR encode -> 10-bit dither.
6. **16-bit readback.** New `GlCompositor.read_content_rgba16()`: read the content FBO (not the window) with `GL_UNSIGNED_SHORT`, flip rows, and pipe it as `-pix_fmt rgba64le`. All 10-bit formats use it, while `sdr` keeps the 8-bit path. This doubles pipe bandwidth (4K is about 66 MB a frame), which is fine offline. Use a pixel-buffer readback a frame late if profiling shows a stall, as the limiter grid does.
7. **8-bit fallback.** If `render_color_format` resolved to `RGBA8` (software GL, or high precision rendering off), the 10-bit formats have no headroom and little benefit. The dialog then shows them greyed out with that reason, and a CLI render with such a format fails with a clear error.

## Capability check

`cleave/ffmpeg.py` gains `available_encoders()`: run `ffmpeg -hide_banner -encoders` once per process and cache the set. `libx265` gates `sdr10`/`hdr10`/`hlg`, and `prores_ks` gates `prores`.

- Built in step 1 as `cleave/render_formats.py`: choice controls cannot grey out one option, so the format row and the dialog list only `offered_render_formats()` (encoder present and in `PIPELINE_RENDER_FORMATS`, which grows as steps 2 and 3 land). SDR (H.264) is always offered.
- A project whose saved format the machine cannot render keeps the saved value in `project.yaml`; the Render dialog opens on the first offered format, and `cleave render` refuses the saved one with the reason (`render_format_unavailable_reason`).
- Checked in step 2: the Windows FFmpeg sidecar (gyan.dev essentials, `docs/dev/releases/windows-freeze.md`) ships `libx265`, and `prores_ks` is built into FFmpeg.

## Output path

`default_project_render_path` and `project_render_output_path` take the extension from the format (`.mov` for ProRes). `cleave render -o` with the wrong extension for the format is an error naming the right one.

## UI and copy

- **Project > Settings > Render:** fps, quality, **format**, then **peak brightness** and **SDR white** (HDR formats only, hidden otherwise, heading included if they get a subheading). Follow the page-layout rules from to-do 3 if that lands first.
- **Render dialog:** the same fields in the same order. The output-info line names the format and the file extension, and the success modal names the format.
- **Help** for format, one entry per choice:
  - SDR (H.264): plays everywhere; 8-bit.
  - SDR 10-bit (HEVC): no banding in smooth gradients; most modern players.
  - HDR10: real highlights on HDR displays and YouTube HDR; looks washed out in players that do not tone-map.
  - HLG: HDR that still looks right on SDR screens; the safest HDR choice for sharing.
  - ProRes: 10-bit master for editing software; large files.
- **Help** for peak brightness and SDR white, in end-user words: "how bright the brightest highlights get" / "how bright normal white (and the overlay cards) look".
- **CLI:** `cleave render --format hdr10 --peak-nits 1000 --sdr-white-nits 203`, defaulting to the project's values.

## Tests

- `project_render.py`: parse and clamp `format`, `hdr_peak_nits`, `sdr_white_nits`; unknown format raises; the YAML round trip (`test_config_snapshot`, `config_schema/persist.py`). See the `change-touchpoints` skill.
- FFmpeg command builder (move it out of `render()` into a pure `ffmpeg_render_args(format, quality, hdr, ...)`): exact args per format, including HDR10 metadata and colour tags.
- Output path extension per format.
- `available_encoders` parsing on a canned `-encoders` listing; greyed-out choices and help.
- GL integration (`tests/cleave/test_hdr_compositing_gl_integration.py` or a new `test_hdr_encode_gl_integration.py`):
  - SDR white in -> PQ code value for 203 nits (about 0.58);
  - 1.0 * peak/white in -> PQ for the peak;
  - the HLG reference point;
  - BT.709 primaries land inside BT.2020;
  - the 10-bit dither step is applied.
- `test_frame_finish.py`: pass order per output encoding; live play never runs the HDR passes.
- End-to-end: a 2-second render per format on a small project, `ffprobe` confirms codec, `pix_fmt`, `color_transfer`, `color_primaries`, and (HDR10) mastering-display side data.

## Docs

- CHANGELOG `### Added`: HDR10, HLG, 10-bit HEVC, and ProRes render formats.
- README feature list, and the guide's Project Settings and Render sections: what each format is for, when to choose HLG over HDR10, and that the editor window still previews in SDR.
- `.claude/rules/gl-post-process.md`: the HDR finish order and the 16-bit readback.
- The Project > Settings and Render dialog screenshots go stale: say so, and retake only if asked.

## Order of work

1. Done. Schema, rows, dialog fields, output path, CLI flags, capability check (no picture change; `PIPELINE_RENDER_FORMATS` holds only `sdr`).
2. Done. Command builder (`render_formats.ffmpeg_render_args`, BT.709 matrix and tags, `-tag:v hvc1` for HEVC, PCM audio in ProRes), 16-bit readback (`read_content_rgba16`), dither step per bit depth, 10-bit formats refused and unlisted on `RGBA8`; `sdr10` and `prores` are in `PIPELINE_RENDER_FORMATS`. Checked end to end with `ffprobe` at 640x360 on the GPU.
3. Done. `finish_content_frame` takes an `OutputEncoding` (`cleave/output_encoding.py`); the HDR display transform scales the rolloff by `display_white`, the peak as a display value (`(peak / sdr_white) ** (1 / 2.2)`, since values are gamma 2.2); `GlPostProcess.apply_hdr_encode` (PQ, or HLG with the BT.2100 inverse OOTF so SDR white lands at 75%); HDR order fade -> overlay -> encode -> 10-bit dither; HDR10/HLG FFmpeg args (BT.2020 output matrix, which FFmpeg applies to untagged RGB; HDR10 metadata); MaxFALL measured on a subsample and printed by `cleave render`. Washout on three projects, SDR vs HDR10: lofiopus mean 0.47 vs 0.49, the others under 0.01 either way, so no recalibration. Checked end to end with `ffprobe` at 640x360 on the GPU.
4. Docs, help, and the end-to-end `ffprobe` tests.

## Part 2: HDR window (later, spike first)

pygame-ce 2.5.8 uses SDL 2.32 with an OpenGL (WGL) context, which cannot present an HDR10 swapchain on Windows. HDR there goes through DXGI. The likely route: render the Play fullscreen content into a Direct3D 11 texture shared via `WGL_NV_DX_interop2`, and present through a flip-model swapchain (`R10G10B10A2` + `DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020`, or FP16 scRGB).

- Scope: Play fullscreen only. The editor and ImGui stay SDR.
- Spike: test the interop on NVIDIA, AMD, and Intel before committing. It is Windows only and untestable on WSL.
- If it works: a machine-level setting, **HDR display** (auto / off), like high precision rendering. Auto turns it on when DXGI reports the output in HDR mode and the interop check passes, and falls back with one toast.
- Cheap interim: an optional **show HDR highlights** view that stripes pixels brighter than SDR white, so the user can see where the HDR grade will go before rendering.
