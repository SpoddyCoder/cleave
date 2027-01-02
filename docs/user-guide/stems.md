[User guide](README.md)

# Working with stems

Everything so far works on the full mix. This page is the next step: separating the song into **stems**, so the kick can drive one visualizer while the vocal line shapes another, and building up to four or more visualizers that come and go with the music.

Stems are worth having when:

- you want to see who is playing, such as a visualizer that waits for the singer;
- a preset reacts too little, or to the wrong thing, on the full mix, and would do better on the drums or bass alone;
- you want three or more visualizers, each with a reason to be on screen.

![Four visualizers in a split screen, each following its stem](images/stems-split-screen.png)

This is a 4-stem project: a visualizer for each stem, sharing the frame in a split screen. On the timeline strip, each one's clips show where its stem plays.

## Choosing 4 or 6 stems

Four stems are drums, bass, vocals, and other. Six gives guitar and piano parts their own visualizers, where four folds them into other. Piano separates less cleanly than the rest, so expect some bleed between piano and other.

You can split a song when you [open it](projects.md#full-mix-or-stems), or later, from a project you have already worked on.

Cleave cleans each stem as it writes it. It takes out everything below 20 Hz, where nothing is audible, and on the bass stem everything above 16 kHz, where separation leaves hiss that is not in the song. Without that, a stem could read as playing on the Mixer's audio meter, and bring in a visualizer that follows it, while you hear nothing. A project separated with an older Cleave keeps its old stems until you choose **Project > Re-separate stems**.

## Separating stems later

In a full mix project, a visualizer's [driving stem](layers.md#driving-stem) list shows every stem, with **(separate...)** after the ones the project does not have. Pick one and Cleave offers to separate the song: into 4 stems for drums, bass, vocals, or other, and 6 for guitar or piano. If the Demucs model for that is not on your computer yet, the dialog says so and downloads it first. Cleave asks to save unsaved changes, separates the song, and opens the project again with the visualizer on the stem you picked. Your other visualizers stay as they were. Choosing a stem in the **Add visualizer** dialog works the same way.

A 4-stem project offers guitar and piano like this too. The six new stems replace the four it has, so clips that follow a stem may move a little.

To separate without picking a stem for a visualizer, choose **Project > Separate stems**. If separating fails, the project opens again as it was. A project that has stems cannot go back to having only the full mix, but any visualizer can use the full mix.

## Visualizers that follow their stems

In a new project with stems, every visualizer follows its stem: it comes in while the stem is playing and goes out while it is quiet, with no timeline to build. So does one you move to a stem while its timeline row still has the clip Cleave gave it. A vocal visualizer waits for the singer, and a bass visualizer drops out with the bass. Cleave works out where each stem plays from the song's analysis when the project opens, and places the clips for you. They have a muted fill and an outline on the strip.

To change what a stem does, edit its clips like any others: drag or trim one, split it, delete it, or [record a take](timeline.md#recording-a-take) over it. The visualizer then keeps all the clips it had as its own, with your change, and stops following its stem. Nothing else in the picture moves, and a message says so, such as **VIZ 3: Vocals now has its own clips**. Clicking a clip only selects it, and Esc during a drag leaves the visualizer following. **Snap clips** and **Set visualizer cuts** do the same to each visualizer they change, though Snap clips leaves it unticked until you choose it.

[Generate timeline](song-markers-and-generate.md#generate-a-whole-timeline) also gives clips to every visualizer it arranges, and so can the commands under [Filling and clearing rows](timeline.md#filling-and-clearing-rows). One visualizer can follow its stem beside others with their own clips.

To switch a visualizer yourself, click the **Follow stem** button (the waveform) on its row's header. It is lit blue while the visualizer follows its stem. Click it while lit and the visualizer keeps its clips, exactly as they are, as your own. Click it again to go back to following. If that would replace clips you have changed, Cleave asks first. Ctrl+Z undoes either.

In [the split screen](layers.md#the-split-screen-in-the-list) the regions wipe to make room, over the **transition** on [Split Screen > Animation](mixer-and-split-screen.md#regions), so the frame opens up as parts come in and closes down as they drop out. Outside it, or with split screen off, a visualizer fades, so the picture thins and fills with the music: it arrives fully at the change, and fades out from it. The fades are those of a hard cut, 1 beat to start with, set under **Hard cuts** on **Timeline > Visualizer Cuts** (see [Cuts and fades](clips.md#cuts-and-fades)); turn **enabled** off there and visualizers switch at once.

### Tuning where the clips fall

These settings, under **Rows that follow their stems** on the Timeline page, tune where the clips fall. They are dimmed when no visualizer follows its stem, and the timeline's lock holds them:

- **sensitivity:** how little sound counts as playing. Raise it to catch quiet parts, such as a soft vocal; lower it so only the louder parts bring a visualizer in. Each stem is judged against its own loudest moments, so a quiet stem is not left out for being quieter than the drums.
- **change on:** where a visualizer may come in or go out.
  - **bar** (the default): on any bar, so changes keep time with the music.
  - **song marker:** only at your [song markers](song-markers-and-generate.md#song-markers), showing a visualizer for a whole section when its stem plays for most of it. With no markers, visualizers change on the bar.
  - **any time:** as soon as the stem starts or stops, without waiting for a bar. Use it for music without a steady beat, or when Cleave did not find the song's bars. Pair it with a length set in time: **transition in** on the Split Screen page for visualizers in the split screen, or **fade lengths in** for hard cuts on Visualizer Cuts for the others.
- **hold:** how long a stem must play, or stay quiet, before its visualizer changes. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines. It counts in bars (1, 2, 4, or 8) when changing on the bar, and in seconds (0.5 to 8) when changing at any time or when the song has no bars. Song markers need no hold, so the row hides.

A visualizer driven by the full mix has one clip for the whole song, and a visualizer whose stem is silent in the song has none. The frame never goes fully dark: when every stem is quiet, the visualizers that were showing stay, or at the start of the song the one closest to playing. Turning a visualizer off (its on/off icon, or M on the [Mixer](mixer-and-split-screen.md#mixer)) still takes it out, and solo still shows only one. To see why a visualizer is out, look at its [on screen now](layers.md#is-a-layer-on-screen) line.

## Building up to four visualizers or more

A new project with stems starts with a visualizer for each one, in a split screen. To get there from a full mix project, one step at a time:

1. **Separate the song** by picking a stem for one of your visualizers, as [above](#separating-stems-later). Your second visualizer, the one that comes and goes, is a good one to give the drums or vocals.
2. **Let it follow its stem.** If you have given the visualizer clips of its own, it keeps them; click **Follow stem** (the waveform) on its timeline row to have the stem place them instead. Cleave asks before your clips go.
3. **Add a visualizer for each part you want to see**, with the **+** on the Layers row, choosing its **driving stem** in the dialog. Each one starts out following its stem. A project can hold eight.
4. **Decide how they share the frame.** Stacked, two or three mostly black presets go well together, but four busy ones wash out: balance them on the [Mixer](mixer-and-split-screen.md#mixer), which has [Washout Guards](mixer-and-split-screen.md#washout-guards) for this. Or turn on [split screen](mixer-and-split-screen.md#split-screen), where each has its own region and the regions wipe to make room as parts come in.
5. **Arrange them.** Leave them all following their stems, edit the clips of the ones you want to control, or [generate a timeline](song-markers-and-generate.md#generate-a-whole-timeline), which brings visualizers in with their stems and builds to the choruses and drops.

Your first visualizer can stay on the full mix behind the others, or go full frame [in front of or behind the split screen](layers.md#the-split-screen-in-the-list).

To shape what each preset hears, see [mix blend](layers.md#mix-blend), which adds some of the full mix back to a thin stem, and [Cleave Effects](layers.md#cleave-effects), which react to the stem on top of the preset.

## Splitting again

To change the split of a project that has stems, choose **Project > Re-separate stems** and pick one; the project's current one is marked. Cleave asks to save unsaved changes, splits the song again, re-extracts its signals, and reopens the project. Your visualizers stay as they are, except that going from 6 stems to 4 moves guitar and piano visualizers to other and clears their Cleave Effects. Picking the current split simply splits the song again.

---

Previous: [Song markers and Generate timeline](song-markers-and-generate.md) | Next: [Mixer and split screen](mixer-and-split-screen.md)
