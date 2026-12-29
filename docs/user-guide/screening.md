[User guide](README.md)

# Screening and the blacklist

Blacklisted presets stay out of your preset folders and out of every list Cleave fills for you. You can blacklist presets by hand with B (see [Curating your presets](preset-library.md#curating-your-presets)), have Cleave screen for bad ones, or import the results of screening Cleave has already done.

## Screening presets for problems

Some presets in big packs are simply broken: they fail to load, crash or hang projectM, load with some of their code broken, show nothing at all, wash out to a white screen, or sit on a pale, featureless picture. Cleave can find them for you and blacklist them, so Populate list, Generate timeline, and a new project's first fill never pick them. Generate timeline and a new project's first fill also skip a list of broken and poor presets that comes with Cleave, even before you screen or import anything, unless you took the preset off a screening blacklist yourself.

Choose **Presets > Screening > Screen presets**. The dialog asks which presets to screen, under **Scope**, and which tests to run, under **Error screening** and **Visual screening**, then estimates how long it will take:

![The Screen presets dialog](images/screen-presets.png)

### What each test finds

| Option | What it does |
| --- | --- |
| Presets | **All presets** screens your whole library. The other choices add a field under this one to pick which: **Layers** screens the folder a layer is browsing (and the folders inside it) plus its preset list, for **All layers** or one layer. **Pack** screens one preset pack, a folder at the top of your presets folder. **Favourites** screens **All favourites** or the favourites with one tag. The dialog remembers both choices until you close Cleave. |
| Re-screen presets screened before | Screens presets again even when they already have a result, for example after updating Cleave. Off by default. |
| **Error screening** | Tests that read each preset without playing it, so they are quick. |
| Load errors | Presets that cannot be loaded: a parse error, an unreadable file, or one that crashes projectM or is still loading after 15 seconds. These are rare, and a preset that fails to load shows nothing. Recommended: on. |
| Shader errors | Presets whose warp or composite shader (the part that moves and colours the picture) is broken, so projectM draws that part with a plain shader instead. About half still look fine, but many run away into a white or washed-out picture. Recommended: on. |
| Missing textures | Presets that ask for a texture image that is not in your texture folders. Most still look fine, but not as their author meant: bright spots often show where a texture would be. Adding a texture folder that holds the image fixes the preset; after you change your texture folders, these presets are screened again. Whiteout and Faded still find the ones that stay washed out, so this test mostly blacklists presets worth keeping. Recommended: off. |
| Compile errors | Presets that load, but with part of their code broken, so projectM plays them without it: the code that runs when the preset starts, on every frame, or on every pixel. A preset whose only broken part is one custom wave or shape is kept. Many still look fine, but not as their author meant, so this test blacklists a lot of presets worth keeping. Hover over a blacklisted preset's `[B]` marker to see which part failed. Recommended: off. |
| **Visual screening** | Tests that play each preset off screen with test music and judge the picture, so they are slower. A few of the presets they find still look fine, but the vast majority are not worth using. Recommended: all on. A preset that fails to load here counts as a load error, even when Load errors is off. |
| Too dark | Presets that show nothing: they stay black, or are too dim to read. A thin bright line on black, which is often just what you want on a layer above others, is kept. Each preset plays about 4 to 10 seconds. |
| Whiteout | Presets that wash out to white and stay there for 5 seconds or more. A preset that flashes white on beats and recovers is kept. Each preset plays about 10 to 15 seconds, so this is the slowest test. |
| Faded | Presets that stay pale, dull, or a plain field of colour, with little to see: a near-white field with thin grey lines, or one plain colour. Fine lines do not count as detail, but real shapes do. A preset that turns fully white counts as a whiteout instead. It shares its 15 seconds with Whiteout, so ticking both costs no more than one. |

The recommended tests start ticked (every test but Missing textures and Compile errors), and the dialog remembers your choice until you close Cleave.

### Tuning the visual tests

Too dark, Whiteout, and Faded have their own settings on **Presets > Screening**: how dark, how white, or how plain, and for how long.

| Setting | What it sets | Default |
| --- | --- | --- |
| Too dark: **level** | How dim counts as dark. **near black** catches only presets that stay black, **very dim** also catches presets too faint to make out, **dim** also catches dark but readable ones, and **murky** also catches muddy ones, such as faint glows or trails on black or a dull dark colour field. Murky can also catch vivid deep blue or purple presets, which the test sees as dimmer than they look. | very dim |
| Too dark: **threshold** | The share of the time a preset must be dark, from 50% to 100%. The test watches each preset from 3 to 10 seconds in, after the fade-in. Lower catches presets that show something only some of the time. | 90% |
| Whiteout: **threshold** | How much of the picture must be white, from 70% to 95%. 95% catches only presets that go fully white, 85% also catches ones with a little detail left, and below about 80% presets with bright phases start to count. | 90% |
| Whiteout: **duration** | How long the picture must stay white without a break, from 2 to 10 seconds, within the 10 seconds watched (from 5 to 15 seconds in). Shorter catches presets that go white often but not for long. | 5s |
| Faded: **brightness** | How bright the picture must be on average before it can count as faded, from 20% to 90%. Raise it to catch only pale, near-white presets; dark presets are left to Too dark. | 45% |
| Faded: **contrast** | The most contrast a picture may have and still count as faded, from 2% to 20%, measured against its brightness. 8% catches near-blank pale or plain fields; around 10% adds hazy presets with soft shapes; well above that, detailed presets start to count. | 8% |
| Faded: **threshold** | The share of the time a preset must be faded, from 50% to 100%, within the 10 seconds watched (from 5 to 15 seconds in). Lower catches presets that flicker between faded and detailed. | 70% |

Highlight any of these settings and press H to see typical lenient, normal, and strict values for it, with how many presets each caught in a test of 500. To go back to the recommended values for all of these at once, choose **Reset to default settings** at the top right of **Presets > Screening**. Cleave asks first, and leaves the as-you-go switches as they are.

If a test took presets you wanted, loosen its settings and run Screen presets again with **Re-screen presets screened before** off: presets it no longer counts come off the blacklist, since changing the setting makes Cleave look at them again.

### Running a screening

To screen just what you are working on, right-click a layer's preset directory row and choose **Screen presets in this folder**, or right-click its preset list (an entry or the page) and choose **Screen presets in this list**. In the preset browser, right-click a folder or pack, or **Favourites** or one of its tags, and choose **Screen presets in this folder** (folders inside it are screened too). The dialog then names what it will screen in place of the choice.

Under its settings the dialog says how many presets it will screen, then about how long each test and the whole run will take. A test that screened some of them before says how many it has left. Presets screened before are skipped, so a second run is usually quick, and the estimate learns your computer's speed after each run. Choose **Screen** to start. Each preset plays off screen for a moment in a separate process, so a preset that crashes projectM cannot close the editor. On a computer with several cores, a few presets are screened at once. A progress dialog shows how far it has got, the preset it is on, how many presets it has blacklisted so far and why (load errors, timeouts, crashes), and the time left. **Cancel** keeps everything screened so far; the next run carries on from there.

When it finishes, Cleave says how many presets it screened and how many it blacklisted, how many of those are new to the blacklist (the rest were blacklisted by an earlier run, which happens when you re-screen), and why. **Review in curation mode** opens [preset curation mode](preset-library.md#curating-your-presets) (asking to save first if you have unsaved changes) with the preset browser on the Blacklisted folder.

### Reviewing what was found

In preset curation mode, **Blacklisted** is a folder in the preset browser, holding **All blacklisted**, **Blacklisted by you**, and one folder per test (**Load errors**, **Compile errors**, **Shader errors**, **Missing textures**, **Too dark**, **Whiteout**, and **Faded**), each with how many presets it holds. Outside curation mode it stays one list. Hover over a preset's `[B]` marker to see why screening blacklisted it.

A preset in Load errors plays black when you step to it, and the yellow message at the top of the preview says why it failed. A preset in Compile errors plays without its broken code, and the message names the code that failed. A preset in Shader errors, Missing textures, Too dark, Whiteout, or Faded plays as you step to it, so you can judge it by eye; for Shader errors and Missing textures the message names the broken shader and its first error, or the textures not found. Shader errors, Missing textures, and Compile errors are partly matters of taste: step through those folders and unblacklist the presets you like.

If screening got one wrong, take it off the blacklist the usual way (B, or its right-click menu): screening will skip it from then on, though you can still blacklist it yourself. To restore a whole folder, right-click it in the browser and choose **Restore all in this folder**, or highlight it and press Delete; Cleave asks first.

### Screening as you go

Screen presets is a one-off sweep of your library. To keep new problems out as you work, **Presets > Screening** has a switch for each test, grouped the same way: **load errors**, **shader errors**, **missing textures**, and **compile errors** under **Screen errors as you go**, and **too dark**, **whiteout**, and **faded** under **Screen visuals as you go**. The recommended ones are on to start with: every test but missing textures and compile errors.

Whenever Cleave chooses presets for you (Populate list, Generate timeline, or Randomize presets), each switched-on test runs on the presets it chose, and any that fail are blacklisted and swapped for another from the same folder. A message says how many it replaced; if a folder runs out of good presets the list comes out shorter, and the message says so. It costs a few seconds to start, plus a fraction of a second for each chosen preset not screened before (more for too dark, whiteout, and faded, which play each preset for several seconds faster than real time). The **Too dark**, **Whiteout**, and **Faded** settings below them apply here too.

### Screening from the command line

`cleave screen-presets` runs the same screening without the editor (close the editor first). It needs a display, since presets play off screen.

| Command | What it does |
| --- | --- |
| `cleave screen-presets` | Screens every preset in your presets folder with the recommended tests and blacklists the ones that fail. Missing textures and compile errors are left out unless you name them. |
| `cleave screen-presets --too-dark` | Screens only for presets that are too dark, at your too dark settings. `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--whiteout`, and `--faded` pick the other tests, and can be combined. |
| `cleave screen-presets --estimate` | Says how many presets need screening and how long it would take, then stops. |
| `cleave screen-presets --dry-run` | Lists what it would blacklist without changing anything. |
| `cleave screen-presets --folder PATH` | Screens one folder. |
| `cleave screen-presets --rescreen` | Screens presets again even when they were screened before. |
| `cleave screen-presets --jobs N` | Screens N presets at once (by default half your CPU cores, at most 3). |

## Importing Cleave's blacklists

Screening a big library takes hours. Cleave ships with blacklists made by screening every preset in the four preset packs projectM hosts (Milkdrop Original, Cream of the Crop, projectM Classic, and En D) with every test, so you can take its results instead. Choose **Presets > Import Cleave blacklists**, or **Import Cleave blacklists** on the **Presets > Library** page. The dialog lists one blacklist per test, with how many presets each holds, under the same **Error screening** and **Visual screening** headings as Screen presets, then **Author's blacklist** under **Picked by hand**: presets Cleave's author watched and blacklisted. Tick the ones you want; the recommended ones start ticked, which is every list but Missing textures and Compile errors. Highlight a list and press H to read what puts a preset on it and how its presets tend to look. **How to import**, below the lists, sets what happens to your own blacklists.

| Option | What it does |
| --- | --- |
| Load errors, Shader errors, Missing textures, Compile errors | The presets each error screening test found. No preset in the four packs fails to load, so Load errors blacklists nothing; it only marks the presets as screened for that test. |
| Too dark, Whiteout, Faded | The presets each visual screening test found, at the default settings. |
| Author's blacklist | Presets that pass every test, but that Cleave's author judged not worth using. |
| Your blacklists | What happens to the presets you have blacklisted already. **Keep and merge** keeps your blacklist and adds the lists to it: a preset you blacklisted keeps its reason, a preset you took off a screening blacklist stays off, and your own screening results are kept. **Clear first** takes every preset off the blacklist, yours included, and forgets every screening result, then imports the lists. |

The yellow line under the settings says how many presets the import would blacklist, how many screening results it adds, and with Clear first how many presets it takes off the blacklist first. Choose **Import** to go ahead. Before anything changes, Cleave saves your preset curation to the `backups` folder, and the message afterwards names the file. The dialog remembers your choices until you close Cleave.

Each imported preset sits in its test's folder under **Blacklisted**, as if you had screened it yourself, and the ones from Author's blacklist sit in **Blacklisted by you**, so you can review and unblacklist presets in [preset curation mode](preset-library.md#curating-your-presets). The screening lists also bring each test's results, so **Screen presets** skips the presets they cover, as long as your projectM build and screening settings match the ones Cleave used. Presets from other packs are not covered; screen them yourself.

## Starting the blacklist over

If the blacklist no longer fits, for instance after an update to projectM fixes presets that used to fail, choose **Reset blacklists** under the Blacklisted counts on the **Presets > Library** page. The dialog lists each blacklist with how many presets it holds; set each to **Include** to reset it or **Exclude** to leave it alone:

| List | What resetting it does |
|------|------------------------|
| Blacklisted by you | Takes the presets you blacklisted yourself off the blacklist. |
| Load errors | Takes the presets Screen presets found failing to load off the blacklist, and forgets which presets were screened, so the next screening looks at every preset again. Presets that still fail are blacklisted again. |
| Compile errors | The same for the presets Screen presets found with broken code. |
| Shader errors | The same for the presets Screen presets found with a broken shader. |
| Missing textures | The same for the presets Screen presets found asking for a missing texture. |
| Too dark | Takes the presets Screen presets found too dark off the blacklist, and forgets those results, so the next screening looks at every preset again. |
| Whiteout | The same for the presets Screen presets found washing out to white. |
| Faded | The same for the presets Screen presets found faded. |
| Restored from screening | Forgets which presets you took off a screening blacklist, so screening looks at them again. |

A list with nothing in it shows Exclude. The yellow line under the settings says how many presets your choice frees. The dialog starts on **Cancel** and remembers your choices until you close Cleave. Favourites and tags stay as they are.

Before anything changes, Cleave saves your whole preset curation to the `backups` folder, and the message afterwards names the file. To get the marks back, choose it in **Restore preset curation** (see [Backing up your curation](preset-library.md#backing-up-your-curation)).

`cleave reset-blacklists` does the same from the command line; close the editor first.

| Command | What it does |
|---------|--------------|
| `cleave reset-blacklists` | Resets every list. |
| `cleave reset-blacklists --load-errors` | Resets only Load errors. Combine `--manual`, `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--too-dark`, `--whiteout`, `--faded`, and `--exemptions` to pick lists. |
| `cleave reset-blacklists --dry-run` | Says how many presets each list holds without changing anything. |

---

Previous: [Your preset library](preset-library.md) | Next: [The timeline](timeline.md)
