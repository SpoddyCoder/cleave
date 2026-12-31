[User guide](README.md)

# Previewing and rendering

## The preview

The preview shows the live output at your video's aspect ratio. Right-click it for quick options:

![Right-click menu on the preview](images/preview-menu.png)

- **Play** or pause.
- **Solo visualizer** to see one on its own.
- **Split screen** to turn [split screen](mixer-and-split-screen.md#split-screen) on or off.
- **Preview quality** (see below).
- **Grab still** saves the current frame as an image in the project's `captures` folder.
- **Play full screen** and **Full screen editor**.

## Playing and moving through the song

| Key | What it does |
| --- | --- |
| Space | Play or pause. |
| Shift+Left / Shift+Right | Skip 2 seconds. |
| Ctrl+Left / Ctrl+Right | Skip 30 seconds. |

While the preview is focused and shows a [placed visualizer](layers.md#placement)'s box, Shift+Left and Shift+Right move the box instead.

You can also click the transport bar's rewind and forward buttons (click for 10 seconds, Shift+click for 2, Ctrl+click for 30, hold to seek quickly, double-click for the start or end), drag the time in the transport bar, or click the timeline strip's ruler.

## Full screen

- **View > Play full screen** (Ctrl+F) shows only the output, across the whole screen, with no editor chrome. Space still plays and pauses, and Esc returns to the editor.
- **View > Full screen editor** (F11) fills the screen with the editor.

## Preview quality

Running several visualizers at once is demanding. With a graphics card, the default **Full quality** runs smoothly and you can leave it alone. Without one (Cleave then draws on the CPU), the preview can stutter, so choose a lighter quality from **View > Preview quality**, or from the preview's right-click menu:

| Quality | What it does |
| --- | --- |
| Output | Every visualizer at the final video size, for judging exactly how the render will look. |
| Full quality | Every visualizer at its displayed size. The default. |
| Balanced | Top visualizer at full size, lower visualizers smaller. |
| Performance | Smaller visualizers. |
| Ultra performance | Smallest visualizers, lightest load. |

On first launch, Cleave checks for a graphics card. If it finds none, it asks whether to set the preview quality to **Performance**. Choose **Use Performance** for a smoother preview, or **Keep Full quality** to leave it. It asks only once; you can change your mind in the View menu at any time.

To see how smoothly the preview is running, turn on **View > Show FPS**, also **show FPS** on Settings > General. The number of frames Cleave draws each second shows in the top right corner of the preview, so you can watch it change as you try each quality. It hides when the preview is too small for it and in Play full screen, and is never part of a render or a grabbed still.

For more detail, press F3 for the frame timer, or turn on **frame timer** in **Settings > Dev Tools**. It lists how long each part of a frame takes, on the processor and on the graphics card, then the window, preview, and picture sizes and whether vsync is on. A **GPU n/a** heading means your graphics driver does not report times.

Preview quality never affects the render, which always runs at full quality and full frame rate.

Milkdrop presets can look different at different sizes. Many draw dots, sprites, and blur at a fixed size in pixels, so in a small preview they fill more of the frame and can look much brighter, even washed out to white, while at 1080p or 4K the same preset can look darker and sparser. Before you render, switch to **View > Preview quality > Output** to see presets as they will look in the video.

## Rendering precision

Cleave draws every visualizer, the mix, the Washout Guards, and Post-FX at 16 bits per colour channel, in the preview and the render alike. Presets draw their trails at 10 bits, so gradients stay smooth and fades reach black cleanly, and bright stacked visualizers keep their detail past white instead of clipping. A gentle rolloff then fits the finished picture to the screen, and a fine grain, too faint to see as grain, keeps gradients from banding in the 8-bit video.

This needs a graphics card. Without one, or on one that cannot draw 16-bit buffers, Cleave draws at 8 bits and tells you once. **Settings > General > high precision rendering** shows **auto (8-bit)** then. On weak integrated graphics that stutters, set it to **off** to draw at 8 bits, at the cost of some banding and harder clipping. It applies to this computer, takes effect at once, and is not saved with the project.

## Rendering a video

When the show is ready, render it to a video file:

1. Set the frame size on **Project > Settings**, under Resolution. The default is 1920 x 1080, and the preview follows its aspect ratio. Under Render on the same page, set the frame rate (**fps**, default 60), **quality**, and **format** the project renders at.
2. Choose **Project > Render** (Ctrl+R), or click **Render** under the Render settings on Project > Settings.
3. The dialog starts on the project's frame rate, quality, and format. Change them here to try something different for this render only; the project's settings stay as they are. Pick the start and end times. The dialog shows the output file name.
4. Press **Render**.

![The Render dialog](images/render-dialog.png)

| Quality | What it does |
| --- | --- |
| normal | Full size, standard quality. |
| high | Full size, best quality, slower. ProRes is the same either way. |

**Format** is the kind of video file the render writes, and lists only the formats this computer can render:

| Format | File | When to choose it |
| --- | --- | --- |
| SDR (H.264) | `.mp4`, 8-bit | The default. Plays everywhere. |
| SDR 10-bit (HEVC) | `.mp4`, 10-bit | Smooth gradients and dark fades without banding. Plays in most modern players and on YouTube. |
| HDR10 (HEVC) | `.mp4`, 10-bit HDR | Real highlights on HDR TVs and monitors, and YouTube HDR. Looks dim and washed out in players that cannot show HDR. |
| HLG (HEVC) | `.mp4`, 10-bit HDR | HDR that still looks right on SDR screens. The safest HDR choice to share. |
| ProRes 422 HQ | `.mov`, 10-bit | A master to edit further in Premiere, DaVinci Resolve, or Final Cut. Large files. |

The 10-bit formats are not listed while Cleave draws at 8 bits, because they would gain nothing (see [Rendering precision](#rendering-precision)). Press H on a format for what each one is for.

Cleave keeps brightness past white as it stacks visualizers and adds bloom. An SDR render rolls that off to fit the screen; an HDR render lets it through as highlights up to the peak you set. When you pick an HDR format, two more settings appear: **peak brightness**, how bright the brightest highlights get (1000 nits suits most HDR TVs and monitors), and **SDR white**, how bright normal white and text layers look (203 nits is the usual level). Choose HDR10 when the video is going to HDR screens or YouTube HDR, where its brightness metadata helps the screen show it as graded. Choose HLG when you cannot tell who will watch it, or where: an SDR screen shows it as ordinary video instead of a dim, grey picture. The editor always previews in SDR, so an HDR render's highlights are brighter than the preview shows; watch the render on an HDR screen to judge them.

A **Render project** dialog tracks progress and tells you when the render is done. The finished video lands in the project's `renders` folder.

---

Previous: [Finishing touches (Post-FX)](post-fx.md) | Next: [Settings and updates](settings.md)
