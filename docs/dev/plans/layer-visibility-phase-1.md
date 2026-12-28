# Layers and clips, phase 1: the strip stands alone

The plan for phase 1 of the [layers and clips proposal](layer-visibility-proposal.md). The strip stops depending on the timeline switch, and its rows show what plays while the timeline is off.

Status: steps 1 and 2 are done, 2026-12-28, with the full test suite passing. Step 3 is next.

**Done when** text can be timed whatever the timeline switch says, and the strip matches the picture in every state.

## Picking this up

- Check that `derived_slots` is in `cleave/viz/timeline_strip_state.py` before starting.
- The strip draws from `strip_lanes`, but it still closes with the timeline, so the only change in the editor is that solo greys the other layers' clips.
- Do one step at a time, in order. Do not open the strip with the timeline off before step 4.
- The full test suite takes over two minutes in one go. Run it as two parts at the same time: `python -m pytest tests/cleave/viz`, and `python tests/run_unit_tests.py --ignore=tests/cleave/viz`, with the Python that [AGENTS.md](../../../AGENTS.md) names.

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

### 3. Make layer rows read-only while the timeline is off

- `timeline_clip_edits.py`: `clip_edits_allowed` needs the timeline on. `strip_clips` gives a layer row no clips while it is off, which blocks clicks, Ctrl+A, and Left/Right in one place.
- `song_marker_controls.py`: its own check, unlocked and not recording. Markers still carry the hidden clips, so they stay in step, but the message leaves them out of its count.
- `timeline_controls.py`: refuse arming, recording, and takeovers with the message. The eye and number keys switch the layer. `strip_target_pressable` agrees with all of it.
- `timeline_pointer.py`, `shell_strip.py`, `timeline_context_menu.py`, `clip_context_menu.py`: no trim handles or move cursor, matching tooltips, and a menu that disables what does not apply and says why.
- `help_content.py`: the strip's help leaves out layer clip and recording keys while the timeline is off.

From reading the code, for whoever picks this up:

- `clip_edits_allowed` has two uses in `song_marker_controls.py`: whether markers carry clips with them, and whether a marker can be dragged. Both need the new check.
- `strip_clips` serves text rows too. Only layer rows go empty.
- `TimelineControls.handle_keydown` swallows most keys while the timeline is locked, before the number keys are read. With the timeline off, the number keys switch layers whatever that lock says. It is the layer's own lock that refuses.
- Mute already does what the eye needs: `toggle_mute` in `mixer_controls.py` calls `LayerMutations.set_enabled` while the timeline is off. `set_enabled` does not check the layer's lock itself.
- `test_clip_selection.py` calls `clip_edits_allowed` directly, and its session may need the timeline turned on. Expect the same in other clip and recording tests.
- The strip cannot be opened with the timeline off yet, so tests build that state themselves. `tests/cleave/viz/test_timeline_strip_rows.py` has a session that follows its stems.

Tests: no pointer, key, or menu route changes a stored lane while the timeline is off; every text clip edit works with the timeline off, and with it locked; markers drag with it off; and stored clips come back unchanged when it is turned on.

### 4. Separate the strip from the switch

- `config_schema/editor.py`, `config.py`, `user_config.py`, `settings_controls.py`: the `show_timeline_strip` preference.
- `session.py`: fill `panel_open` from the preference.
- `controls.py`: `_show_timeline_enabled` stops opening and closing the strip and only refreshes the layers. One new method shows or hides the strip and saves the preference. Hiding hands the focus to the navigator, as `close_timeline_panel` does now, and is refused during a take with a message.
- `commands.py`: **View > Timeline strip**, ticked while shown, with Ctrl+T. It is disabled in preset curation.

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
