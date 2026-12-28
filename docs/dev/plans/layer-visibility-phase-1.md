# Layers and clips, phase 1: the strip stands alone

The plan for phase 1 of the [layers and clips proposal](layer-visibility-proposal.md). The strip stops depending on the timeline switch, and its rows show what plays while the timeline is off.

Status: steps 1 to 3 are done, 2026-12-28, with the full test suite passing. Step 4 is next.

**Done when** text can be timed whatever the timeline switch says, and the strip matches the picture in every state.

## Picking this up

- Check that `TIMELINE_OFF_CLIPS_REASON` is in `cleave/viz/timeline_clip_edits.py` before starting.
- The strip draws and refuses correctly with the timeline off, but it still closes with the timeline. The one way to see that state today is Undo: it does not open or close the strip, so undoing "Turn timeline on" leaves it open.
- Do one step at a time, in order. Step 4 is the first that changes much for users, so it needs its `CHANGELOG.md` entry, and any guide statement it makes wrong corrected, in the same change. Step 5 has the rest.
- The full test suite takes over two minutes in one go. Run it as two parts at the same time: `python -m pytest tests/cleave/viz`, and `python tests/run_unit_tests.py --ignore=tests/cleave/viz`. (`run_unit_tests.py` always adds the whole `tests` folder, so naming files does not narrow it.) Use the Python that [AGENTS.md](../../../AGENTS.md) names.

## What changes for the user

- The strip is on screen by default. **View > Timeline strip** (Ctrl+T) hides or shows it, and Cleave remembers the choice. Turning the timeline on or off, Generate, and Undo no longer open or close it.
- With the timeline off, each layer's row shows when it plays: its stem's clips, or one clip for the whole song. These clips cannot be edited yet.
- Text rows work the same with the timeline on or off.

The timeline switch, Automatic layer visibility, the takeover, and the project file all stay as they are until phase 2.

## What each layer row shows

| Timeline | Automatic layer visibility | Clips on the row | Look |
| --- | --- | --- | --- |
| On | Either | The row's own | As now |
| Off | On, song analysed | Where its stem plays | Placed by Cleave |
| Off | On, no analysis | Whole song | Placed by Cleave |
| Off | Off | Whole song | Placed by Cleave |

- **Placed by Cleave** is the proposal's look: a solid, darker shade of the layer's colour with a brighter outline. A whole-song clip has it too in this phase, because it cannot be edited either.
- **A layer that is off**, with the timeline off, keeps its clips in grey.
- **Solo** greys the other layers' clips, with the timeline on or off. The proposal has this in phase 2, but it uses the same drawing, and without it the strip does not match the picture.
- **Preview and calibration** do not change what the rows show.

## Decisions

1. **`timeline.panel_open` stays, with one meaning: the strip is on screen now.** It is filled from a new editor preference, `show_timeline_strip` (on by default), instead of from `timeline.enabled`. Preset curation and the latency calibrations still close the strip for a while, without touching the preference. Keeping the field leaves about 130 uses in tests alone.
2. **One function picks a row's lane.** `strip_lanes(session)` in `layer_visibility.py` returns every row's lane, and whether Cleave worked it out (`derived`) or it is the row's own. Only the strip reads it in this phase. Phase 2 moves the frame path and the rest onto it.
3. **It ignores solo.** `stem_presence_applies` turns false during solo, so the strip cannot use it to choose a lane, or every row would jump to a whole-song clip.
4. **The eye is the layer's own switch while the timeline is off**, as Mute already is, and so are the strip's number keys. Today both would start a takeover that does nothing. The eye then shows the switch (drawn since step 2), not whether the stem is playing at this moment, as a text row's eye does. A locked layer refuses.
5. **Read-only means the row says why.** Edits, arming, and R on a layer row give one message: "Turn the timeline on to edit layer clips", or "to record".

## Traps found in the code

- **An off layer's stem lane comes out as the whole song.** `stem_presence_lanes` never lets the frame go dark, so a stem worked out alone is held on throughout. It needs a way to skip that step for layers that are off.
- **`StemPresenceCache` holds one result.** Asking for the layers that are on, then those that are off, would rebuild both every frame. Off layers need a second cache.
- **The strip draws one lane and edits another.** Hit testing uses the drawn clips, while selecting and editing read the stored ones. Unless selection is blocked too, a click on a stem's clip could select a hidden clip.
- **Song markers share the clip edit check.** `clip_edits_allowed` also decides whether a marker can be dragged. Adding the timeline switch to it would stop markers moving while the timeline is off.
- **Timeline clip layers would show red "no preset" arrows**, since a stem's clips hold no presets. With the timeline off these layers hold one preset, so the row should name that one.
- **Fades differ.** Clip cut fades and glide apply with the timeline on, and Layout's transition applies when following stems. The strip must draw whichever the picture uses.

## Steps

Each step passes the tests on its own. The strip only becomes visible with the timeline off in step 4, so no commit shows the wrong clips.

### 1. Work out the rows (done)

What step 2 can use, all in `cleave/viz/layer_visibility.py`:

- `strip_lanes(session)` gives a `StripLane` for each layer: its `lane`, and `derived`, which is true for clips placed by Cleave. A derived lane always has its start level set.
- `stem_presence_fades(session, slot)` gives the fade the picture uses while a layer follows its stem. It is off in the split. Use it for both the hard and soft cut fades.
- `strip_lanes` says nothing about on/off or solo. Work out which rows are grey from `layer.enabled` (only while the timeline is off) and `solo_slot`.

What was built:

- `cleave/stem_presence.py`: let `stem_presence_lanes` and its cache skip the never-dark step.
- `cleave/viz/session.py`: a second cache for layers that are off.
- `cleave/viz/layer_visibility.py`: add `strip_lanes`. Move the fade out of `stem_presence_level` into a function that the strip can share.

Tests, in `test_stem_presence_visibility.py`: each line of the table above; an off layer's lane has gaps and does not move the others; solo changes no lane; and for layers that are on, the strip's level equals the picture's at sampled times, in stack and split, with fades.

### 2. Draw them (done)

What step 3 can use:

- `TimelineViewState` has `derived_slots` (rows whose clips Cleave placed) and `dimmed_slots` (rows drawn grey). While the timeline is off it also leaves out armed rows, takeovers, recording, and the selection on layer rows, whatever the session holds.
- The eye already shows the layer's own switch while the timeline is off. Step 3 only has to make pressing it change that switch.
- Derived rows draw no trim handles.
- `strip_presets(session, slot)` in `preset_schedule.py` names a timeline clip layer's preset for the strip. `row_presets` still reads the stored clips, for the inspector and the clip menu.

Choices made on the way:

- Solo decides alone while it lasts: a soloed layer that is off is not grey, since the picture shows it.
- Grey wins over the placed-by-Cleave look, and has no outline. It is the same grey as a text row that is off.
- In a light theme the placed-by-Cleave fill is paler, with a darker outline, because it mixes toward the empty row's colour.
- `auto_preset_path`, or else `playlist.current`, was right for the preset a layer holds. A project copy is named after the preset it came from.

Tests are in `tests/cleave/viz/test_timeline_strip_rows.py`, with name contrast on the new fills in `test_palette.py`. The strip was also drawn to images for six states, in a dark and a light theme and at 75% UI scale, and looked at.

### 3. Make layer rows read-only while the timeline is off (done)

What step 4 can use:

- The strip is ready to open with the timeline off. Every route onto a layer row's clips refuses, and text rows, song markers, and each layer's own switch work.
- `clip_edits_allowed` needs the timeline on. `strip_clips`, `selected_clip`, and `selected_clips` give nothing on a layer row while it is off, so the inspector shows no clip there. A selection made earlier comes back with the timeline.
- `tests/support/timeline_strip.py` has `ComposedStrip`, the editor's controls and pointer over a drawn strip. `tests/cleave/viz/test_timeline_off_rows.py` builds the timeline off state on it.

Choices made on the way:

- There are three messages, not two, beside each other in `timeline_clip_edits.py`: to edit layer clips, to record, and to override visibility (Shift+Enter and the row menu).
- A clip placed by Cleave takes no pointer at all, so a song marker's line can be dragged through it, and a drag on it pans while zoomed.
- Ctrl+X, Ctrl+V, and Ctrl+D on a layer row give the message too, though the menu items are disabled.
- Arms and takeovers made earlier are kept but not shown, and return with the timeline. A take still running when the timeline goes off can be stopped as usual.
- In the ruler's Timeline submenu, Snap clips, Snap clips to markers, and Set cut type are disabled with the reason. Generate and Reset stay, since they turn the timeline on. The same buttons on the Timeline pages still work with it off, as before.

### 4. Separate the strip from the switch

- `config_schema/editor.py`, `config.py`, `user_config.py`, `settings_controls.py`: the `show_timeline_strip` preference.
- `session.py`: fill `panel_open` from the preference.
- `controls.py`: `_show_timeline_enabled` stops opening and closing the strip and only refreshes the layers. One new method shows or hides the strip and saves the preference. Hiding hands the focus to the navigator, as `close_timeline_panel` does now, and is refused during a take with a message.
- `commands.py`: **View > Timeline strip**, ticked while shown, with Ctrl+T. It is disabled in preset curation.

From reading the code, for whoever picks this up:

- `show_fps` is the pattern to copy for the preference: `config_schema/editor.py`, `config.py`, `user_config.py`, `SettingsControls.set_show_fps`, and `_SHOW_FPS` in `commands.py`. It also has a Settings row, which this preference does not need.
- `session.py` sets `panel_open=enabled` in two places, one for each `TimelineRuntime` it can return. `session_from_cfg` has `cfg.editor` to read the preference from.
- `_show_timeline_enabled` in `controls.py` has two callers: `_after_timeline_enabled_change`, and the `on_timeline_on` callback that Generate and Reset use. Undo and Redo already leave the strip alone, since `edit_history.py` sets `timeline.enabled` itself.
- `_begin_calibration_ui` and `_restore_calibration_ui` save and restore `panel_open`, so they should work unchanged.
- Preset curation closes the strip through `_prepare_curation_runtime` and `_reload_active_config(panel_open=False)` in `editor_mode_controls.py`. Leaving it rebuilds the session, which then fills `panel_open` from the preference.
- T alone is already the tags key on preset rows (`row_hotkeys.py`). Nothing uses Ctrl+T.
- The strip now shows in more tests' sessions. Fixtures that expect it closed with the timeline off will need changing.

Tests: the switch, Generate, and Undo leave the strip alone; hiding it marks nothing as unsaved and survives a restart; curation and both calibrations close it and put it back; and Ctrl+T works from every panel but not in a text field.

"A take shows the strip" needs nothing yet, since R only works on the strip until phase 3.

### 5. Documents

- User guide: the timeline introduction, Generate ("opens the strip"), presets on clips with the timeline off, text on the strip, the Mixer's note on Mute if it needs it, the window tour, and the shortcut table.
- `CHANGELOG.md`, `README.md` if it mentions the strip, [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md), and the status lines here and in the proposal.
- `.claude/skills/update-user-guide/scripts/common.py`, which uses the strip's open and close methods.
- Screenshots of the whole window with the timeline off will be out of date. Retake them after phase 2, not now.

## Check in the editor

The tests cannot settle these, and two earlier builds passed theirs and failed in use:

1. In a new project, time a credits card without turning the timeline on.
2. Play a song that follows its stems and watch rows and picture change together, in stack and in split.
3. Change stem sensitivity on the Layout page and watch the clips move.
4. Turn a layer off, then solo another. Off and placed by Cleave should be easy to tell apart.
5. Hide the strip, restart, and bring it back.

## Left for phase 2

- Editing a stem's clips, the Follow stem button, and filling rows.
- The reasons an empty row gives, and the on screen now line.
- Moving the frame path, Mixer, preset schedule, frame fill, and visual limiter onto `strip_lanes`, which then needs a better name.
- Off layers with the timeline on: the switch is still ignored there.
