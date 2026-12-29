[User guide](README.md)

# Your preset library

Your preset packs, favourites, and tags belong to Cleave rather than to one project, so every project shares them. To put presets on a layer, see [Choosing presets](presets.md).

## The Presets menu

The **Presets** menu looks after your preset library, which every project shares:

| Item | What it does |
| --- | --- |
| Library | Counts what your library holds. See [The Library page](#the-library-page). |
| Manage preset tags | Lists your favourite tags, to show, rename, delete, or add them. See [Managing tags](#managing-tags). |
| Preset curation mode | Plays one layer on its own, for working through your presets and marking the keepers. It is ticked while you are in it; choose it again to go back to your project. See [Curating your presets](#curating-your-presets). |
| Import Cleave favourites | Adds the author's favourite presets to yours, or just the new ones after an update. See [Importing Cleave's favourites](#importing-cleaves-favourites). |
| Screening | Finds broken and bad-looking presets and blacklists them, in one sweep or as you work. See [Screening and the blacklist](screening.md). |
| Import Cleave blacklists | Blacklists the presets Cleave has already screened for you. See [Importing Cleave's blacklists](screening.md#importing-cleaves-blacklists). |
| Download preset packs | Fetches any packs you do not have yet. See [Preset packs](#preset-packs). |
| Check for new presets | Reads the presets folder again after you add to it. See [Adding more presets](#adding-more-presets). |
| Back up / Restore preset curation | Saves your favourites, tags, blacklist, and screening results, and brings them back on this or another computer. See [Backing up your curation](#backing-up-your-curation). |

## The Library page

**Presets > Library** counts what your library holds, in three groups. Each heading shows its total on the right:

- **Presets:** how many presets your library holds, then how many of them are **favourites**.
- **Tagged:** how many presets have a tag, then how many have each of your tags. A preset with several tags counts under each, but once in the total. **Import Cleave favourites** and [**Reset favourites**](#starting-your-favourites-over) sit under it.
- **Blacklisted:** how many presets are blacklisted, then how many you blacklisted (**by you**) and how many each [screening test](screening.md#what-each-test-finds) found. **Import Cleave blacklists** and [**Reset blacklists**](screening.md#starting-the-blacklist-over) sit under it.

A preset with copies in several packs counts once. The counts update as you curate and after Check for new presets.

Double-click a count under a heading, or highlight it and press Enter, to [open the preset browser](presets.md#browsing-without-a-layer) there: **favourites** in All favourites, each tag on the presets with that tag, and each Blacklisted count on the presets blacklisted for that reason.

## Preset packs

**Presets > Download preset packs** offers the same six packs as the [Welcome to Cleave step](getting-started.md#the-welcome-to-cleave-step): [Cleave Presets](#cleaves-own-presets), Milkdrop Original, Milkdrop Textures, Cream of the Crop, projectM Classic, and En D. It fetches the ones you do not have yet. Once they are downloaded, Cleave checks for new presets straight away, so they are ready to use.

## Adding more presets

Many thousands of Milkdrop presets are available online. Copy preset folders into `presets` (see [Where your files live](projects.md#where-your-files-live)) and texture packs into `textures`, and they appear the next time you browse.

When you add a new pack folder, Cleave picks it up the next time you open a project, showing "New Milkdrop presets found, re-indexing" while it reads the folder. A very large collection can take a while, but only the first time.

Presets added to an existing pack folder, or added while Cleave is open, are not picked up automatically. Choose **Presets > Check for new presets** for those, and your favourites, blacklist, and collections will include them. Cleave asks first; choose **Check** to go ahead (the help column explains it in full). A dialog then shows progress, and Cancel leaves everything as it was. When it finishes, a message says how many presets Cleave found and how many of them are new.

## Cleave's own presets

The Cleave Presets pack holds 47 presets, from equalizers and scopes to borders and full scenes, in the **cleave-presets** folder of your preset library. They come in four folders.

**Spectrum and Meters** has clear readouts. They suit a [placed layer](layers.md#placement) in a corner, or a layer over something else:

- **Analyzer Curve:** a smooth, filled curve like a studio analyzer, with a thin peak line above it.
- **Analyzer Curve Thick:** Analyzer Curve with a line three times as thick, easier to read when small.
- **Bubble Bands:** 24 glowing bubbles, bass to treble, that swell and rise with their band.
- **Dot Matrix:** 64 columns of round lights, a rainbow from bass to treble, growing up and down from the middle.
- **LED Bars:** a 32-band equalizer, green to red, with peaks that hang and fall.
- **LED Bars 16:** LED Bars with 16 wide bars, for a small box or a chunky look.
- **LED Bars 64:** LED Bars with 64 narrow bars, for more detail.
- **LED Bars Ember:** LED Bars in deep red, orange, and pale gold.
- **LED Bars Ice:** LED Bars in deep blue, cyan, and white.
- **Logo Bars:** the Cleave logo brought to life. Bars in its six colours are mirrored around a white waveform, and the two halves split apart on bass hits.
- **Logo Bars Full:** Logo Bars without the waveform, so solid bars grow from the centre to the top and bottom.
- **Mirror Floor:** 64 thin rainbow bars on a glossy floor that reflects them.
- **Mirror Floor 24:** Mirror Floor with 24 wide bars.
- **Radial Spectrum:** the LED Bars bands around a circle, with the bass at the bottom.
- **Radial Spectrum 64:** Radial Spectrum with twice as many bars.
- **Stereo Bars:** left and right channels growing out from the centre, with the bass at the bottom.
- **Stereo Bars 16:** Stereo Bars with 16 thick bars a side.
- **VU Meters:** two needle meters, left and right, with a lamp that lights in the red. The meter faces stay lit in silence.
- **Waterfall:** a scrolling history of the sound, bass on the left and treble on the right.

**Scopes** has presets drawn from the waveform:

- **Lightning Scope:** a crackling electric arc that branches and flares on kicks.
- **Oscilloscope:** the waveform as a glowing green trace.
- **Oscilloscope Thick:** Oscilloscope with a much thicker trace.
- **Radial Scope:** the waveform around a circle, sending coloured echoes outward.
- **Radial Scope Thick:** Radial Scope with a much thicker trace and echoes.
- **Silk Ribbons:** four coloured strands that drift across the frame and leave soft trails.
- **Three Band Scope:** treble, mid, and bass as three separate traces.
- **Three Band Scope Thick:** Three Band Scope with much thicker traces.
- **Vectorscope:** left against right, so wide stereo spreads out. A mono sound draws loops.

**Borders** has decorative frames for the whole picture or for one layer. The middle stays empty, and they stay lit in silence. See [Adding a border](#adding-a-border).

- **Bar Border** (medium): a rainbow equalizer around the frame, its bars growing inward, with the bass at the bottom and the treble at the top.
- **Border Scope** (thin): a thin white line along all four edges, with the waveform running around just inside it.
- **Border Scope Thick** (medium): Border Scope with bolder lines and a waveform that swings further.
- **Comet Border** (thin): four comets chase around a fine rainbow line, faster on kicks.
- **Flame Border** (thick): fire that licks inward from every edge and climbs with the level.
- **Gilded Border** (medium): gold art deco lines with stepped corners, a light that sweeps across them, and small sparkles.
- **Marquee Border** (medium): theatre bulbs that chase around the frame and all flash on kicks.
- **Neon Border** (medium): a pink and a blue neon tube with rounded corners, glowing brighter on kicks.
- **Silk Border** (thick): six flowing threads of coloured light that sway wider as the music gets louder.
- **Stained Glass Border** (thick): jewel-coloured panes in a gold frame that light up one by one.
- **Stardust Border** (thick, soft): twinkling stars that drift along the edges and thin out toward the middle.

**Scenes** has pictures driven by the spectrum, made to carry the whole frame:

- **Aurora:** curtains of green and violet light that climb with the bands, bass on the left.
- **City Blocks:** a block of lit towers, one for each band, with the bass at the back.
- **Ink Spectrum:** plumes of coloured ink that rise from the bottom and curl.
- **Mandala:** the spectrum folded into turning petals that send echoes outward.
- **Neon Terrain:** a wireframe landscape that rolls toward you under a setting sun. A sound takes about three seconds to travel from the horizon to the front.
- **Pulse Rings:** a glowing ring that spreads from the centre on each kick, each in a new colour. Dark in silence.
- **Ridgeline:** white lines stacked into a mountain range, newest at the front.
- **Spectrum Tunnel:** a flight through the last few seconds of the spectrum.

They adjust to loud and quiet stems, and work on one stem or the full mix. Most have a black background, so a blend mode such as screen lets the layers below show through. To have one in another colour, use the layer's [Colour settings](layers.md#layer-colour).

Cleave downloads the pack on first start. [Importing Cleave's favourites](#importing-cleaves-favourites) tags them `utility`, and they come first when you browse that tag. They are there for you to place yourself: **Generate timeline** and the splash leave out every preset tagged `utility`, your own included. Take the tag off a preset to let them pick it.

### Adding a border

To put a moving border around the whole picture, whatever the [Layout](layout-and-mixer.md):

1. Give a layer a preset from the **Borders** folder, and set [preset switching](presets.md#preset-switching) to **never**.
2. On the layer's **Placement** page, turn **placed layer** on. Click the grid button and choose **Full frame**.
3. Move the layer to the top of the Layers list, so nothing covers it. Any blend mode but **solid** keeps the picture showing through the middle.

To frame another placed layer instead, drag the border's box until it snaps to that layer's edges. Keep **edge softness** at 0%, or the border fades out. To change a border's colours, use **hue** or **tint** in the layer's [Colour settings](layers.md#layer-colour). Border Scope is white, so only tint colours it.

## Curating your presets

Preset packs run to thousands of presets of very mixed quality. **Preset curation mode** is built for working through them quickly and marking the keepers. Choose **Presets > Preset curation mode** to enter it. It switches straight away, unless you have unsaved changes, when Cleave asks whether to save them first.

![Preset curation mode](images/preset-curation.png)

Curation mode reduces the editor to a single layer playing the full song, so each preset is judged on its own. Step through with Left/Right and mark presets as you go:

| Key | What it does |
| --- | --- |
| F | Toggle favourite. |
| B | Toggle blacklist. Blacklisting asks first. Blacklisted presets are excluded from browsing preset folders, and from Populate and random picks, even when they are also favourites. A layer set to browse Blacklisted still picks from there. Taking a preset that screening blacklisted off the blacklist also tells screening to leave it alone from now on. |
| T | Choose the preset's tags: tick or untick them, then Confirm. |

The same keys work on a layer's **preset** row and on its preset list entries, outside curation mode too, and the same actions are in the preset's context menu.

Curation never moves, copies, or deletes preset files, and your marks survive renaming or moving a preset. The layer's page also has its **Audio** settings, so you can hear how a preset reacts to one stem instead of the full mix.

To return to your project, click **Back to editor** under the layer list in the navigator, or choose **Presets > Preset curation mode** again.

## Tagging favourites

Tags sort your favourites into groups of your own, such as `a-tier`, `b-tier`, or `lots-of-black`. A preset can have as many tags as you like, so one tag can say how good a preset is while another says what it looks like.

- **Tag a preset:** right-click it and choose **Tags**, or press T. A dialog lists every tag with a tickbox, ticked for the tags the preset already has. Click a tag, or highlight it and press Space or Enter, to tick or untick it, then choose **Confirm**. Nothing changes until you confirm; **Cancel** or Esc leaves the preset's tags as they were. The list scrolls when you have more tags than fit. **New tag** asks for a name, then brings you back to the list with the new tag ticked and your other ticks kept.
- **Tags are for favourites:** tagging a preset also makes it a favourite. Unfavouriting a preset (F) also takes off its tags, and the message says how many.
- **Browse a tag:** in the preset browser, open **Favourites** to see **All favourites** and one folder per tag. Open a tag to see just its presets. A layer can play All favourites or a tag the same way it plays a folder, and **Populate list** fills the list from it. **Jump to directory** on the preset directory row lists them too. The project saves the tag, so the layer is still in it when you reopen the project, with any presets you have tagged since.
- **Tags and projects:** tags belong to your library, not to a project. If you delete or rename a tag that another saved project uses, or open the project on a computer without that tag, the layer keeps its preset and its preset list, and its preset directory row says the tag was not found. Choose another folder, or add a tag with that name.
- **Names:** a tag name can be up to 40 characters, cannot contain `/` or `\`, and must differ from your other tags by more than capital letters.

### Managing tags

Inside **Favourites** in the preset browser, right-click a tag folder to **Rename** or **Delete** it, or highlight it and press F2 (rename) or Delete. The **New tag** row at the end of the Favourites list, or a right-click anywhere in Favourites, adds a tag. To see every tag in one place, choose **Presets > Manage preset tags**: it lists your tags, each with how many presets it holds in brackets and three buttons on its right. The pencil renames the tag and the bin deletes it (after you confirm); either way you come back to the list. The arrow closes the list and opens the preset browser in that tag, [with no layer chosen](presets.md#browsing-without-a-layer). **New tag** at the bottom adds one, and **Close** shuts the list. From the keyboard, Up and Down move between tags, Left and Right pick a button, and Enter presses it; F2 renames the highlighted tag and Delete deletes it.

- **Rename** keeps the tag on its presets, and a layer playing the tag stays on it. A new name can differ from the old one only in capital letters.
- **Delete** asks first. The tag comes off its presets, which stay favourites, and a layer playing the tag moves to All favourites. Restoring a curation backup brings a deleted tag back.

## Importing Cleave's favourites

You don't have to start from nothing: Cleave comes with a list of its author's favourite presets, and videos made from favourites tend to look much better than ones made from the whole library. Choose **Presets > Import Cleave favourites**, or the same button on the **Presets > Library** page. The dialog says how many favourites it would add. Choose **Import** to go ahead.

- **Your choices come first.** Your own favourites, tags, and blacklist stay as they are, and a preset you have blacklisted is left out. Cleave saves your preset curation to the `backups` folder first.
- **Import tags too** (on to start with) also brings in the author's tags, such as `a-tier`, `lots-of-black`, `novelty` (faces and other one-off scenes), and `utility` (spectrum displays, scopes, and other useful presets, including [Cleave's own](#cleaves-own-presets)). A tag you already have by the same name is shared, so untick this to keep your own tags to yourself.
- **Presets you don't have yet:** the list draws on [Cleave Presets](#cleaves-own-presets), Milkdrop Original, Cream of the Crop, and projectM Classic. Favourites from a pack you have not downloaded show up once you download it.

Later versions of Cleave may come with more. A message in the editor tells you once when there are new ones, and importing again adds only those. Any you have since unfavourited stay off, unless you [reset your favourites](#starting-your-favourites-over).

## Starting your favourites over

To clear your favourites in one go, or only the ones with certain tags, choose **Reset favourites** under your tags on the **Presets > Library** page, beside Import Cleave favourites. The dialog lists each of your tags with how many presets it holds; set each to **Include** to reset it or **Exclude** to leave it alone:

| List | What resetting it does |
|------|------------------------|
| Each tag | Deletes the tag and takes its presets out of your favourites. |
| Cleave's favourites | Takes the presets on the list you imported from Cleave out of your favourites, including any that were already yours before you imported it. Listed only once you have imported. |
| No tags | Takes your own favourites that have no tag out of your favourites. |
| Presets also excluded | What happens to a preset that is in something you include and something you exclude, such as one with two tags. **Keep** (the default) leaves it a favourite with the tags you excluded. **Clear** takes it out of your favourites too. |

Everything starts on Include, so Reset clears the lot unless you exclude something. The yellow lines under the settings say how many favourites and tags would go, and how many presets are kept because you also excluded them. With a lot of tags the list scrolls. The dialog starts on **Cancel** and remembers your choices until you close Cleave. Your blacklist and screening results stay as they are.

To take out only the favourites you imported, include **Cleave's favourites**, exclude the rest, and set **Presets also excluded** to **Clear**.

Layers keep the preset they are playing, and one browsing a tag that is deleted moves to **All favourites**. A layer browsing favourites has no new presets to pick from until you favourite some more. **Import Cleave favourites** offers the ones you cleared again; once you have cleared every favourite it offers its whole list, including any you had unfavourited.

Before anything changes, Cleave saves your whole preset curation to the `backups` folder, and the message afterwards names the file. To get your favourites and tags back, choose it in **Restore preset curation** (see [Backing up your curation](#backing-up-your-curation)).

`cleave reset-favourites` does the same from the command line; close the editor first.

| Command | What it does |
|---------|--------------|
| `cleave reset-favourites` | Resets every tag, Cleave's favourites, and your untagged ones. |
| `cleave reset-favourites --tag dark` | Resets only that tag. Repeat `--tag` for more, and add `--untagged` for your own favourites with no tag. |
| `cleave reset-favourites --cleave --shared` | Clears the favourites you imported from Cleave, tagged or not, and keeps the rest. |
| `cleave reset-favourites --tag dark --shared` | Also clears its presets that are in another tag, or Cleave's favourites, that you are keeping. |
| `cleave reset-favourites --dry-run` | Says how many favourites and tags would go without changing anything. |

## Backing up your curation

Your favourites, tags, blacklist, and screening results can take a long time to build up. Keep a copy, or carry them to a new computer or a fresh install of Cleave:

1. Choose **Presets > Back up preset curation**. A dialog says how many favourites, blacklist marks (yours and the ones screening made), tags, and screening results it will save, and the folder it saves to; nothing changes until you choose **Back up**. Cleave then saves a small file named like `cleave-curation-2026-11-28-140512.json` (a few MB once you have screened a large library) in the `backups` folder (see [Where your files live](projects.md#where-your-files-live)) and tells you what it holds. **Show in folder** opens the folder so you can copy the file.
2. On the other computer, choose **Presets > Restore preset curation** and pick the file. The picker starts in the `backups` folder; use Home, Drives, or Windows files to find a copy saved elsewhere.
3. If the backup's screening results were made with different settings from yours (a different Too dark, Whiteout, or Faded setting, a newer version of a test, or a different projectM build), Cleave first lists each test that differs and how, such as "threshold 90% in the backup, 80% here". Choose **Import anyway** to carry on, or **Cancel**.
4. Cleave shows what the backup holds and how many of its presets are in your presets folder. Choose:
   - **Merge** to add the backup's favourites, tags, blacklist marks, and screening results to yours. A tag in the backup joins your tag of the same name, ignoring capital letters. Where a preset already has a different screening result, the backup's wins.
   - **Replace** to clear your current curation first, so you end up with exactly what the backup holds.

Before either one changes anything, Cleave saves your current curation as another backup in the same folder, so you can always go back by restoring that file.

Marks follow each preset's contents, not its file name or folder, so they still apply after a preset is renamed, moved, or copied to another computer, on Windows or Linux. A backup can be restored before you install the presets it names: their marks apply as soon as you add those packs.

A backup keeps why each preset was blacklisted, which presets screening should skip, and every screening result, passes included. Restored results count as screened, so **Screen presets** skips those presets instead of spending hours on them again. Results imported with **Import anyway** count as made with your settings; to check those presets with your own settings, use **Reset blacklists** for those tests after restoring, then screen again.

Backups from earlier versions of Cleave still restore, without screening results, and the oldest ones with every blacklist mark counted as your own. **Replace** clears your screening results too, so after replacing from an older backup the next **Screen presets** checks every preset again.

Backups hold only your marks, not the presets themselves, so install your preset packs on the new computer as well (**Presets > Download preset packs**, or copy your `presets` folder across).

### Backing up curation from the command line

On Linux, or from a script, the same backup and restore are available without opening the editor. Close the editor first, since it reads your curation when it starts:

| Command | What it does |
| --- | --- |
| `cleave backup --presets` | Saves a backup to the `backups` folder. Add a file or folder name to save it somewhere else. |
| `cleave restore <file>.json` | Merges a backup into your curation, saving your current curation first. |
| `cleave restore <file>.json --replace` | Clears your current curation, then restores the backup. |

From a source checkout, run these as `./cleave.py backup --presets` and so on.

---

Previous: [Choosing presets](presets.md) | Next: [Screening and the blacklist](screening.md)
