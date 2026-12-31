[User guide](README.md)

# Finishing touches (Post-FX)

**Post-FX** are finishing effects applied to the combined picture, each with its own on/off switch. They are all off in a new project. They are listed in the order they are applied.

They change only the layers below the line in the Layers list that reads **Post-FX applies below**. In a new project that is every visualizer and no text. See [The Post-FX line](layers.md#the-post-fx-line) to choose which layers they change.

| Effect | What it does |
| --- | --- |
| Mirror | Reflects the picture into a symmetric pattern, or turns it into a kaleidoscope. |
| Bloom | A soft glow around the bright parts of the picture. |
| Colour | Grades the picture's brightness, contrast, and colour. |
| Fade | Fades up from black at the start of the song and down to black at the end. |

Turn an effect on with the icon on its navigator row, **enabled** at the top of its page, or E. The lock on the Post-FX row covers them all, and every setting is described in the help column.

Highlight rolloff, chroma boost, and the visual limiter, which deal with stacked visualizers piling up, are on the Mixer's [Washout Guards](mixer-and-split-screen.md#washout-guards) page.

## Mirror

Mirror folds the picture onto itself for a symmetric, mandala-like look. It works on the finished picture, after the Washout Guards and before bloom and the fade, so bloom glows around the mirrored shapes. Layers above the Post-FX line are not reflected. Pick a **mode** under **Pattern**:

| Mode | What it does |
| --- | --- |
| horizontal | The left half mirrored onto the right (the default). |
| vertical | The top half mirrored onto the bottom. |
| quad | The top-left quarter mirrored into all four corners. |
| kaleidoscope | A wedge from the centre of the picture repeated around it, like a kaleidoscope. |

In horizontal, vertical, and quad, **flip** under the mode keeps the other side instead: the right half, the bottom half, or the bottom-right quarter. In kaleidoscope, **segments** and **zoom** take its place under **Pattern**, and a **Turn** heading adds **rotation** and **spin**:

| Setting | What it does |
| --- | --- |
| segments | How many wedges repeat around the centre, from 2 to 16 (6 to start). Few keep more of the preset's shapes; many make a busier pattern. |
| zoom | How close the kaleidoscope looks into the centre. Above 100% it repeats the busy middle; below, it takes in more of the picture. |
| rotation | Which slice of the picture the kaleidoscope repeats, like turning its tube: the pattern changes while its shape stays put. |
| spin | Keeps turning the kaleidoscope, in degrees a second; below zero turns the other way. It follows the song's time, so the render matches the preview. |

Many Milkdrop presets swirl out from the centre of the screen, which is where the kaleidoscope folds, so they make strong patterns. A spin of a few degrees a second keeps the pattern moving without fighting the preset's own motion; if the middle of a preset is too busy, raise the zoom.

## Bloom

Bloom makes waveforms, sparks, and bright shapes spill light into the dark around them, for a hazier, more luminous look. It works on the finished picture, after the Washout Guards and before the fade, so the guards do not fight it and the fade still takes it to black. Its settings sit under two headings: **Glow** for what glows and how far (threshold and radius), and **Mix** for how the glow is laid back over the picture (strength and blend).

| Setting | What it does |
| --- | --- |
| threshold | How bright a part of the picture must be to glow. Many presets are bright already, so the default of 60% keeps the glow on the highlights; lower it for a softer, all-over haze. |
| radius | How far the glow spreads, as a share of the picture height, so a small preview and a full-size render glow alike. |
| strength | How bright the glow is; over 100% it outshines the light it comes from. |
| blend | **screen** (the default) lightens without burning bright areas to white; **add** is hotter and can clip. |

If a bright preset turns to a white wash with bloom on, raise the threshold or lower the strength, or keep the blend on screen.

## Colour

Colour grades the finished picture, to give a whole video one look or to bring presets with clashing colours into one palette. It works after bloom, so the glow is graded too, and before the fade. Layers above the Post-FX line, such as text in a new project, keep their own colours. Every setting starts neutral, so switching it on changes nothing until you move one; switch it off and on again to compare before and after. Its settings sit under three headings: **Light** for the whole picture's brightness and contrast, **Colour** for saturation, hue, and temperature, and **Tones** for the shadows, midtones, and highlights on their own.

| Setting | What it does |
| --- | --- |
| brightness | Brighter or darker, from half as bright at -100% to twice as bright at +100%. Black stays black, so a dim preset brightens without turning grey. |
| contrast | Darks darker and lights lighter; below zero, a softer, flatter look. |
| saturation | How strong the colours are: 100% as they are, 0% black and white, up to 200% more vivid. |
| hue | Shifts every colour round the colour wheel, from -180 to +180 degrees, while greys stay grey. |
| temperature | Warmer (toward orange) or cooler (toward blue). |
| shadows | Raises or lowers the darkest parts. Above zero the blacks turn grey, for a faded, filmic look. |
| midtones | Brightens or darkens the middle tones, leaving black and the brightest parts nearly where they are. |
| highlights | Brightens or dims the bright parts, with black left as it is. |

Most Milkdrop presets are bright, saturated shapes on black, so small moves go a long way. To brighten a dim preset, try midtones or brightness before shadows, which greys the black background. A preset that is already vivid can band or clip above 100% saturation. To tame one that burns to white, lower the highlights.

## Fade

Fade brings the picture up from black at the start of the song and takes it down to black at the end. It works last, on the finished picture. Layers above the [Post-FX line](layers.md#the-post-fx-line) are drawn over it, so the credits of a new project still show while the picture is black. A border visualizer moved above the line does too.

| Setting | What it does |
| --- | --- |
| Fade in: start, end | When the picture starts to appear, and when it reaches full brightness, in seconds from the start of the song. A new project has 0 and 15. |
| Fade out: start, end | When the picture starts to go, and when it is black, in seconds before the end of the song, so start is the larger number. A new project has 4 and 0. |
| type | How each fade moves: **linear** at one speed, **smoothstep** (the default) starting and ending slowly, and **ease_out_cubic** and **ease_out_expo** starting fast and settling. |

One switch, **enabled**, covers both fades.

---

Previous: [Text](text.md) | Next: [Previewing and rendering](preview-and-render.md)
