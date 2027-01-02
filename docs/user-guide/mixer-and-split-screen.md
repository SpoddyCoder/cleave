[User guide](README.md)

# Mixer and split screen

The **Mixer** is the first row in the navigator, and the page a project opens on. It balances your visualizers against each other. [Washout Guards](#washout-guards), the page under it, keeps bright ones from piling up to white. [Split Screen](#split-screen), the next row down, gives each visualizer its own part of the frame instead of laying them on top of one another. All three come into their own with two or more visualizers; with one, there is little to balance.

## Mixer

The **Mixer** page shows every visualizer on one card, in the same order as the navigator, so you can balance them against each other, then an [Output](#output) card for the finished frame, set off from them by a solid band. The **blend mode** and **opacity** columns are named on a narrow row above the cards, ruled off from them by a line, which stays in view as the cards scroll, with an **audio** button at its right end (see [Audio controls](#audio-controls)), and each visualizer card has two lines:

- A drag handle and the visualizer's number and [name](layers.md#naming-visualizers) (with an icon if it is a [placed visualizer](layers.md#placement)), then its **blend mode** list, then its **opacity** fader, marked with a drop: a thin rail filled in the visualizer's colour (the same as its row on the timeline) with a handle, also in the visualizer's colour, at the current opacity. Hover or drag it to see the percentage. The handle is what tells the fader apart from the meters below it. The visualizer's name dims while the visualizer is not on screen; hover it to see [why](layers.md#is-a-layer-on-screen).
- **S**, **M**, and **FX**, then two meters: the **audio** level of what drives the visualizer, the full mix or a stem, under the blend mode, marked with a speaker, and the **light** the visualizer adds under the fader, marked with a light bulb.

![The Mixer with its audio controls showing](images/mixer.png)

**S** (solo) shows only this visualizer; press it again to bring the others back. **M** (mute) turns the visualizer off, and lights yellow while it is off. It is the same switch as the visualizer's power icon in the navigator and on the timeline strip, so a muted visualizer stays out even when it has a clip at the playhead. **FX** opens the visualizer's Effects page, where its Cleave Effects are.

To change the visualizer order, drag the handle in front of a card's number (or the number itself) up or down, the same as a visualizer row in the navigator. With split screen on you can also drag it [into the split screen or out of it](#the-mixer-with-split-screen-on). The card lands next to the one it passed, and text layers stay where they are. When there are visualizers on both sides of [the Post-FX line](layers.md#the-post-fx-line), it shows between their cards. Press Esc while dragging to put the visualizer back. A locked visualizer's handle cannot be dragged.

Double-click a card to open the visualizer's own page in the inspector, where its preset, stem, and other settings are. This works on a locked card too. Double-clicking the **Split screen** card opens [Split Screen](#split-screen), and the **Output** card opens [Washout Guards](#washout-guards).

Keys on a selected card:

| Key | What it does |
| --- | --- |
| Left / Right | Opacity, by 1%. |
| PgUp / PgDn | Opacity, by 10%. |
| B / Shift+B | Next / previous blend mode. |
| S | Solo. |
| M or E | Mute. |
| Enter | Type an opacity. |
| A | Show or hide the [audio controls](#audio-controls). |

The clip under the playhead can change a visualizer. A yellow tick on the fader shows the opacity the visualizer actually has at the playhead (its opacity times the clip's level). A `*` after the blend mode, as in `add*`, means the clip uses another blend mode. Hover over the card to see both.

The Mixer's lock, beside its name in the navigator, and the visualizer's own lock both stop the card being changed. Solo still works while a card is locked.

### Two visualizers together

With a full picture in front and a lighter one behind, or the other way round, a good order to work in is:

1. Put both on screen, and press **S** on each card in turn to see what it brings.
2. Choose which one leads. Leave it at 100%, and bring the other down until it supports it; 50 to 70% is a good place to start.
3. If bright parts still run together, choose a preset with more black in it for one of them, or try another [blend mode](#blend-modes): **lighten** never brightens the overlaps, and **cover** puts shapes cleanly in front.

Or give each its own space, with [split screen](#split-screen) or a [placed visualizer](layers.md#placement).

### Blend modes

**Blend mode** controls how a visualizer combines with everything beneath it. There are eight:

- **colour** (the default) keeps stacked visualizers vivid. Overlaps still glow, but each pixel takes its colour mostly from the strongest, most colourful visualizer there, and a visualizer on its own keeps its exact colour. The other modes work on each colour channel separately, so as visualizers pile up the colours drain towards a pale grey.
- **screen** is the plain overlay, the classic Milkdrop look: black is see-through and overlaps brighten.
- **add** gives hotter overlaps that burn out to white. Good for a visualizer that is mostly black between hits, such as one on the drums.
- **lighten** keeps whichever visualizer is brighter, so overlaps never get brighter than either visualizer on its own.
- **multiply** darkens the visualizers beneath it: white leaves them alone and black blacks them out. On the bottom visualizer it shows nothing, since there is nothing beneath it to darken. Lowering its opacity fades the darkening away.
- **difference** inverts colours where bright visualizers overlap, for a psychedelic look.
- **cover** hides what is behind the visualizer's bright parts and lets it show through the dark ones, so shapes pass in front of [text](text.md#text-and-post-fx) or another visualizer instead of glowing over it. Anything from about half brightness up covers completely. Lowering its opacity darkens the bright parts first, then makes them see-through.
- **solid** covers the visualizers beneath it, black included. Use it for a [placed visualizer](layers.md#placement), or lower its opacity to let what is behind show through evenly.

Highlight a card to see every mode described in the help column. A visualizer in the split screen has no blend mode of its own; the [split screen](#blending-the-split-screen) has one for all of them.

### Opacity

**Opacity** sets how strongly the visualizer shows, down to 0% for hidden. Drag the fader's handle, or click anywhere along the fader, to set it, or select the card and press Left/Right (1%) or PgUp/PgDn (10%). Press Enter on the card to type a value.

### Setting every visualizer at once

To give every visualizer the same blend mode or opacity at once, click the **blend mode** or **opacity** heading (left or right click; it lights up under the pointer) and point at **Set all to**. Blend mode lists every blend mode, and opacity lists 0%, 25%, 33%, 50%, 66%, 75%, and 100%; the value every visualizer already shares is ticked. Locked visualizers are left alone, and a locked Mixer leaves them all alone. Setting every visualizer to 0% and then raising them one at a time is a quick way to bring visualizers in from nothing.

### The meters

The two meters show what the controls are working with.

The **audio** meter (green) is how loud the full mix, or the visualizer's stem, reaches its preset at the playhead, with any mix blend added and its [audio gain](layers.md#audio-gain) applied, so you can see which visualizers have something to react to; it empties while playback is paused. Gain is set on the [audio controls](#audio-controls) line or the visualizer's own page, and the meter moves as you change it. When the gain pushes the level past full scale, the meter pins full and its right end lights yellow, staying lit for a second after the level drops back. projectM does not clip, so nothing breaks, but waveforms can grow until they run off the frame; lower the gain if that is not the look you want.

The **light** meter is how much brightness the visualizer adds to the frame right now: its picture's average brightness times the opacity it is shown at, effects and the timeline included. Two visualizers at the same opacity can add very different amounts of light, and this meter is the quickest way to find the one washing the frame out. A thin tick holds the recent peak for a moment before it falls. A red line marks the highest the meter has read and stays there, so after a playthrough you can see which visualizer hit hardest; right-click the meter (its bulb or its bar) and choose **Reset this peak** or **Reset all peaks** to clear it. The red line keeps its place when you leave the Mixer page and clears only when you reset it; hover the meter to read it, such as `max 87%`.

Hover over either meter to see what it shows; when the visual limiter is dimming a visualizer, hovering the card also says how much opacity it is taking off, such as `limiter -28% opacity`, updated once per half second.

### Audio controls

Click the **audio** button at the right end of the headings row, or press A on a card, to give every card a third line for what its preset hears: a **gain** fader, marked with sliders, under the audio meter, and a **mix** ([mix blend](layers.md#mix-blend)) fader, marked with two arrows joining, under the light meter. Hover or drag a fader to see its value, such as `Audio gain: 1.50`; gain runs from 0 at the left end to 5.0 at the right. Drag a fader, or click anywhere along it, while you watch the preset respond; the audio meter rises as you raise the gain or blend in more of the mix. The faders stay put while the Mixer or the visualizer is locked. A visualizer that follows the full mix leaves mix greyed out. Click **audio** again (the button is lit blue while the line shows), or press A, to hide the line. Right-click **audio** for the same switch as a menu item. The project remembers whether the line is showing.

### The Mixer with split screen on

The cards of the visualizers in the split screen are indented under a **Split screen** card, with a line down their left side. The **Split screen** card has [a blend mode and opacity for all of them](#blending-the-split-screen). A card above it is in front of the split screen, and one below the indented cards is behind. While the split screen hides a card's visualizer, the card has a crossed-out eye after its name.

- Drag a card in among the indented ones, or out from them, to change who is in the split screen.
- Drag the **Split screen** card by its handle to move the whole split screen past the other cards. The lock on **Split Screen** in the navigator holds it.
- Click the arrow at the left of the **Split screen** card, or press F on it, to fold the split screen down to that card. Nothing can be dragged into it while it is folded.

While split screen is on, each visualizer in it fills its own region at full strength, so its card leaves out the blend mode and opacity (your settings are kept for when you turn it off). A visualizer outside the split screen keeps both, and **Set all to** changes only those. The audio and light meters move up to the first line in their place. Solo, mute, FX, and the meters still work. The light meter shows how bright the visualizer's own picture is, at full strength, however small its region, so a visualizer with a quarter of the frame can still read full. It measures the whole picture, not only the part its region shows, and reads empty while the visualizer has no region. The Output card's regions bar shows how much of the frame each visualizer holds.

The cards of visualizers in the split screen stay two lines with the audio controls showing: the gain and mix faders sit on the second line, under the meters.

### Blending the split screen

Above its visualizers' cards, the split screen has a card of its own, **Split screen**, with a **blend mode** and an **opacity**. They treat the regions as one layer and decide how it goes over the layers behind it, such as text or a full-frame visualizer. It starts on solid at 100%, which hides whatever is behind.

| To | Set |
| --- | --- |
| Let what is behind show through the dark parts of the presets | **cover**, which keeps the regions in front, or **screen**, which lights both up |
| Let it show evenly through the whole split screen | **solid**, with the opacity lowered |
| Hide it completely | **solid** at 100% |

All of the [blend modes](#blend-modes) work here. How much shows depends on the presets: ones that leave much of the frame black leave room for it, and ones that fill the frame hide nearly all of it with cover. A bright visualizer behind can take over the regions, so lower its own opacity if it does. Any part of the frame that no visualizer holds shows what is behind, whatever the setting.

Select the card and press Left/Right or PgUp/PgDn for the opacity, and B or Shift+B for the blend mode. The Mixer's lock holds both. With nothing behind the split screen, leave it on solid at 100%.

### Output

The last card, **Output**, shows what the finished frame looks like after the Washout Guards, before [Post-FX](post-fx.md) (mirror, bloom, colour, and fade). It leaves out the layers above [the Post-FX line](layers.md#the-post-fx-line). Its one switch, **M**, mutes the guards; the guards' settings are on [Washout Guards](#washout-guards).

Each bar starts with an icon so you can tell them apart at a glance: squeezing arrows for the limiter, a light bulb for light, a gauge for drive, and tiles for regions. The limiter figure sits right above its bar.

The limiter, drive, and washout lamp show while the Washout Guards [have something to guard](#washout-guards), and the regions and hot lamp in their place while they do not.

| Reading | Where | What it tells you |
|---|---|---|
| Limiter figure | under blend mode, first line | How much opacity the visual limiter is taking off the visualizers, such as `-28%`, or `limiter off` when it is not running. It is averaged over each half second and updated once per half second so you can read it. A background visualizer, which gives way first, can lose more than this, and the leading visualizer less |
| Light | under opacity, first line | How bright the frame is on average. The meter and its peak tick move with every frame, and a red line holds the highest it has read until you right-click the meter and choose **Reset this peak** or **Reset all peaks**; hover it for the percentage, averaged over each half second and updated once per half second so you can read it |
| Limiter bar | under blend mode, second line | The same cut as a bar that grows from the right with every frame, like a compressor's gain reduction meter, full when the visualizers have lost all their opacity |
| Drive | under opacity, second line | How much of the frame is washed out before the limiter dims it, which is what the limiter reacts to, against its threshold in yellow. The part past the line shows in orange |
| Regions | under blend mode, first line | How much of the frame each visualizer holds, in its timeline colour. Hover over it for a list of every visualizer that holds part of the frame, with its share |
| Washout lamp | before Output, first line | Lights red while more of the frame than the visual limiter's threshold is bright but has lost its colour, even after the limiter, the pale wash stacked visualizers pile up to, and stays lit for a second so you catch it. Hover it for the share of the frame washed out, averaged over each half second and updated once per half second so you can read it |
| Hot lamp | before Output, first line | Lights red while more than a sliver of the frame is near white, and stays lit for a second so you catch it |

Where visualizers lie on top of one another, use the card to tune how the visualizers combine. If the drive sits past the threshold and the limiter works hard through most of the song, the visualizers are too bright together: lower their opacity, or pick a gentler blend mode, rather than leaning on the limiter. If the washout lamp keeps lighting, the visualizers are piling up to a pale wash even where the limiter lets them through: lower the opacity of the brightest visualizers (their light meters show which), pick a gentler blend mode, or raise chroma boost to win back colour. The guards keep a stacked frame from reaching white, which is why there is a washout lamp here instead of the hot lamp. **WG** opens the Washout Guards page, as does Enter or a double-click on the card. **M**, in line with the visualizer cards' mute buttons, mutes all the guards at once, the same switch as the on/off icon on the Washout Guards row in the navigator, and lights while they are off: mute them to watch the meters with the visualizers stacked raw, then unmute, and each guard comes back as it was. It does nothing while the Mixer is locked. **FX**, in line with the visualizer cards' FX buttons, opens Post-FX on its first page, Mirror, where the tabs lead on to the other effects on the finished frame.

With split screen on and no visualizer over it or showing through it, the Washout Guards stand down, so the card leaves out the limiter and M is dimmed. WG still opens [their page](#washout-guards), which says why. The first line holds the hot lamp before Output, then the regions bar, then the light.

## Washout Guards

**Washout Guards**, under the Mixer, holds what keeps bright visualizers from piling up to flat white, which only happens when visualizers lie on top of one another, and a boost to win back the colour that takes:

- **visual limiter:** works like an audio compressor for washout, dimming the visualizers when too much of the frame turns bright and grey and letting them recover afterwards. It reads the same washout as the Mixer's washout lamp, after the other guards have done their work, so a busy but colourful frame is left alone. Its **threshold** is how much of the frame may wash out before it acts (45% in a new project), and the Mixer's washout lamp lights when the frame passes it. Lower it to guard harder, or raise it to let more of the stack's glow through. In a timeline made by **Generate timeline**, background visualizers give way first and the leading visualizer least. The Mixer's [Output](#output) card shows how hard it is working.
- **highlight rolloff:** compresses highlights so stacked visualizers do not clip to flat white. A highlight comes down in lightness and keeps its hue and colour, so it turns a deeper colour instead of a darker grey; it gives up colour only where the screen cannot show it. A gentle rolloff of its own always fits the finished picture to the screen, whether split screen is on or off; this one adds to it, and is the one you tune.
- **chroma boost:** increases colour intensity, to win back saturation that stacking visualizers drains out. It is off in a new project.

The **enabled** row under **General**, at the top of the page, switches all three at once, as does the on/off icon on the Washout Guards row in the navigator (or E on the page). They cover the layers below [the Post-FX line](layers.md#the-post-fx-line): a visualizer above it is never dimmed, and does not count as washout. Turn the guards off to see the visualizers stacked raw; each guard keeps its own setting, so turning them back on restores them as they were.

The regions of a split screen never pile up: each pixel is a mix of the visualizers that meet there, never brighter than the brightest of them. So with split screen on the guards run only while a visualizer below the Post-FX line sits in front of the split screen, or behind it where it [shows through](#blending-the-split-screen). A placed visualizer does not count. Any other counts whether or not it is showing, so the look does not jump as its clips come and go. Then:

- The visual limiter dims only those visualizers, since dimming one in the split screen would leave a dark patch.
- Highlight rolloff and chroma boost, when they apply to each layer, change only those too. When they apply to the finished picture, they change all of it, the regions included.
- With the split screen above the Post-FX line, the guards treat the picture under it as they do with split screen off, and leave the split screen alone.

While they have nothing to guard, the **Washout Guards** row in the navigator is dimmed and its on/off icon is held; hover either to see why. The page holds only a note that says the same. Their settings are kept for when they run again.

Each guard has more settings under its switch, such as the limiter's **ratio** (how hard it dims) and **release** (how long the visualizers take to recover). The help column describes them all.

## Split screen

**Split Screen**, under the Mixer in the navigator, decides how your visualizers share the frame. It is off or on:

- **off**: visualizers lie on top of one another, front to back in the Layers list. Each visualizer's blend mode and opacity, set on the [Mixer](#mixer), decide how it combines with the ones below.
- **on** (how a new project with stems starts): the frame is divided into regions, one per visible visualizer in the split screen, using a pattern such as strips, bars, radial slices, or a flowing plasma. As the timeline, or [visualizers that follow their stems](stems.md#visualizers-that-follow-their-stems), bring visualizers in and out, the regions resize to make room. Each visualizer fills its own region at full strength, so blend mode and opacity no longer apply to it: they are left off its Mixer card, and the clip rows on the timeline leave them out. Your settings are kept for when you turn split screen off. This is why a project can look brighter with split screen on than with it off, where you may have lowered opacity to keep the visualizers from washing out.

Two visualizers on the full mix share a split screen as well as four on stems do: a new clip on one wipes it in beside the other.

You choose who is in it. The Layers list has a **Split screen** row with its visualizers under it, and every other layer goes in front of it or behind it: see [The split screen in the list](layers.md#the-split-screen-in-the-list). Each visualizer starts in the split screen, except a [placed visualizer](layers.md#placement), which never is. The split screen as a whole has [a blend mode and opacity](#blending-the-split-screen) that decide how it goes over the layers behind it.

To turn it on or off, click the on/off icon on the **Split Screen** row in the navigator or at the top right of its page, set **split screen** on the page, press E while the row is selected, or choose **Split screen** in the preview's right-click menu.

Its lock holds everything on its two pages, and the split screen's place in the Layers list. The Mixer has a lock of its own, which holds [the split screen's card](#blending-the-split-screen).

### Regions

The **Split Screen** page also holds the shape of the regions. Its settings are dimmed while split screen is off, and you can still change them. Under **Shape**:

- **pattern:** the shape of the regions: strips, bars, radial, checker, or plasma. Radial cuts the frame into slices from the centre, sized so that each covers the same area whatever the shape of the video. Checker gives every visualizer the same number of tiles.
- **density:** how many times the pattern repeats across the frame. At 1.0x each visualizer gets a single region. Checker may use more tiles than that, to keep them close to square. Plasma starts at 5.0x and the other patterns at 1.0x: changing the pattern moves density to its starting value, unless you have set your own.
- **invert:** reverses the order in which visualizers are given regions.
- **seed** (plasma only): pick a different plasma shape.
- **feather:** how soft the edges between regions are, from hard lines at 0% to the most overlap at 100%. A new project starts at 40%.

The **Animation** page, under Split Screen in the navigator and on its own tab, holds how the regions change. Under **Transition**, set how long the regions take to wipe when a visualizer comes in or goes out:

- **transition in:** what the length is counted in. beats (the default) and bars follow the song's tempo, so a wipe keeps time with the music; time counts in seconds. Switching keeps the length as close as it can.
- **transition:** 1/4, 1/2, 1 (the default), 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or 0.0 to 5.0 seconds. 0 is instant.

Visualizers outside the split screen, and every visualizer while it is off, fade by their [cuts](clips.md#cuts-and-fades) instead. Wipes play only as the song plays: when you seek, move the playhead while paused, or turn a visualizer on or off while paused, the frame shows the new regions at once.

---

Previous: [Working with stems](stems.md) | Next: [Text](text.md)
