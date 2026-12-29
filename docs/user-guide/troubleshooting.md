[User guide](README.md)

# Troubleshooting

## No visuals appear

Cleave needs Milkdrop presets to draw anything. Get the starter set from **Presets > Download preset packs**, or add your own preset folders (see [Adding more presets](preset-library.md#adding-more-presets)).

## A layer does not show

Its page says whether it is on screen, and why not: see [Is a layer on screen?](layers.md#is-a-layer-on-screen). If it is on screen but black, look for a [problem mark](layers.md#when-a-layer-has-a-problem) on its row, and check its opacity on the [Mixer](layout-and-mixer.md#mixer).

## The preview stutters

Choose a lighter **View > Preview quality**, and see [Preview quality](preview-and-render.md#preview-quality) for ways to measure it. It never affects the render.

## The visuals are out of time with the music

Wireless headphones and some other outputs play sound late, so the preview runs ahead. Open **Settings > Latency** and click **Measure audio latency**, press Left/Right until the flash and the beep land together, then Apply. It only delays the preview, never the render.

## Markers and recorded clips land late

Markers and clips you tap in during playback can land a little off the beat, from sound and keyboard delay. Open **Settings > Latency**, click **Calibrate tap timing**, and press Enter on each long, low tone until your timing settles, then Apply. Later taps move back by that much; anything already placed stays put.

## A render stops because the graphics driver stopped drawing

Cleave checks once a second that the graphics card is still drawing, and stops the render if it is not, so you do not end up with a video frozen on one frame. The unfinished file stays in the project's `renders` folder and is not worth keeping. Close other programs that use the graphics card, including other renders, then render again.

## Stem splitting is very slow

Separation is far faster on an NVIDIA GPU. On Windows, tick the CUDA Toolkit in **File > Download packages**.

## Reporting a crash

Turn on **Settings > Dev Tools > crash log**; it takes effect the next time Cleave starts. After a crash, **Open crash log folder** just under it takes you to the file to attach to your report. Include the version from **Help > About Cleave** too.

---

Previous: [Keyboard shortcuts](keyboard-shortcuts.md)
