"""The Mixer: mute, solo, opacity, blend, locks, reorder, and the playhead readout."""

from __future__ import annotations

from types import SimpleNamespace

import pygame

import pytest

from cleave.viz.session import set_layer_order
from cleave.layer_order import POST_FX_LINE
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.mixer_controls import mixer_channel_state
from cleave.viz.navigator import SPLIT_SCREEN_PAGE_ID, layer_node_id
from cleave.viz.row_spec import apply_field_double_click, row_inert
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_specs.mixer import mixer_playhead_text
from cleave.viz.drag_reorder import DRAG_MIXER
from cleave.viz.mixer_meters import OutputReading
from cleave.viz.shell_inspector_mixer import (
    LIMITER_OFF,
    cut_text,
    gain_at,
    gain_fraction,
    gain_tooltip,
    limiter_text,
    mixer_layer_label,
    mixer_card_three_line,
    mixer_layer_tag,
    mix_tooltip,
    opacity_at,
    opacity_tooltip,
    regions_tooltip,
)
from cleave.viz.shell_widgets import RowDrag
from tests.support.viz import keydown, make_controls, press_layer_row

_CARD = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")


@pytest.mark.parametrize("follow", (False, True))
def test_mute_is_the_layers_own_switch(follow: bool) -> None:
    controls = make_controls(("layer_1",), follow_stem=follow)
    layer = controls.session.layers["layer_1"]
    assert layer.enabled
    controls.mixer.toggle_mute("layer_1")
    assert not layer.enabled
    assert mixer_channel_state(controls.session, "layer_1", 0.0).muted
    controls.mixer.toggle_mute("layer_1")
    assert layer.enabled


def test_mute_disarms_and_refuses_during_a_take() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    timeline = controls.session.timeline
    timeline.armed_slots.update(("layer_1", "layer_2"))
    controls.mixer.toggle_mute("layer_1")
    assert timeline.armed_slots == {"layer_2"}
    timeline.recording = True
    controls.mixer.toggle_mute("layer_2")
    assert controls.session.layers["layer_2"].enabled


def test_solo_enters_and_exits() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.mixer.toggle_solo("layer_2")
    assert controls.session.solo_slot == "layer_2"
    controls.mixer.toggle_solo("layer_2")
    assert controls.session.solo_slot is None


def test_mixer_lock_and_layer_lock_both_hold_the_card() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.opacity_pct = 50
    controls.session.mixer_locked = True
    controls.mixer.step_opacity("layer_1", 5)
    controls.mixer.step_blend("layer_1", 1)
    controls.mixer.toggle_mute("layer_1")
    assert layer.opacity_pct == 50 and layer.enabled
    controls.session.mixer_locked = False
    layer.locked = True
    before = layer.blend_mode
    controls.mixer.step_opacity("layer_1", 5)
    controls.mixer.step_blend("layer_1", 1)
    assert layer.opacity_pct == 50 and layer.blend_mode == before
    layer.locked = False
    controls.mixer.step_opacity("layer_1", 5)
    assert layer.opacity_pct == 55


def test_card_keys_step_opacity_cycle_blend_and_mute() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.opacity_pct = 50
    press_layer_row(controls, _CARD, keydown(pygame.K_RIGHT))
    assert layer.opacity_pct == 51
    press_layer_row(controls, _CARD, keydown(pygame.K_PAGEDOWN))
    assert layer.opacity_pct == 41
    before = layer.blend_mode
    press_layer_row(controls, _CARD, keydown(pygame.K_b))
    assert layer.blend_mode != before
    press_layer_row(controls, _CARD, keydown(pygame.K_b, mod=pygame.KMOD_SHIFT))
    assert layer.blend_mode == before
    press_layer_row(controls, _CARD, keydown(pygame.K_m))
    assert not layer.enabled
    press_layer_row(controls, _CARD, keydown(pygame.K_s))
    assert controls.session.solo_slot == "layer_1"


def test_playhead_level_and_clip_blend_follow_the_timeline() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    session.layers["layer_1"].opacity_pct = 60
    session.layers["layer_1"].blend_mode = "add"
    session.timeline.glide = 0.0
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[SlotCue(0.0, 0.5, blend="multiply")],
    )
    state = mixer_channel_state(session, "layer_1", 5.0)
    assert state.level_pct == 30
    assert state.clip_blend == "multiply"
    view = controls.build_view_state(paused=True, position_sec=5.0)
    text = mixer_playhead_text(view.tracks["layer_1"])
    assert "30% at the playhead" in text
    assert "multiply" in text


@pytest.mark.parametrize("follow", (False, True))
def test_the_playhead_readout_is_the_rows_clips(follow: bool) -> None:
    controls = make_controls(("layer_1",), follow_stem=follow)
    controls.session.layers["layer_1"].opacity_pct = 60
    state = mixer_channel_state(controls.session, "layer_1", 5.0)
    assert state.level_pct == 60
    controls.session.layers["layer_1"].enabled = False
    assert mixer_channel_state(controls.session, "layer_1", 5.0).level_pct is None


def test_opacity_at_maps_the_rail_and_clamps() -> None:
    assert opacity_at(100.0, 200.0, 100.0) == 0
    assert opacity_at(100.0, 200.0, 200.0) == 50
    assert opacity_at(100.0, 200.0, 400.0) == 100
    assert opacity_at(100.0, 200.0, 50.0) == 0


def test_card_tag_leads_its_label_and_follows_the_stack_order() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    set_layer_order(controls.session, [POST_FX_LINE, "layer_2", "layer_1"])
    view = controls.build_view_state(paused=True, position_sec=0.0)
    for slot in ("layer_1", "layer_2"):
        tag = mixer_layer_tag(view, slot)
        assert mixer_layer_label(view, slot).startswith(f"{tag}: ")
    assert mixer_layer_tag(view, "layer_2") == "VIZ 1"
    assert mixer_layer_tag(view, "layer_1") == "VIZ 2"


def test_regions_tooltip_lists_every_layer_holding_part_of_the_frame() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))
    view = controls.build_view_state(paused=True, position_sec=0.0)
    shares = (("layer_1", 0.25), ("layer_2", 0.0), ("layer_3", 0.75))
    assert regions_tooltip(view, shares).split("\n") == [
        f"{mixer_layer_label(view, 'layer_1')}  25%",
        f"{mixer_layer_label(view, 'layer_3')}  75%",
    ]
    assert regions_tooltip(view, None) == ""


def test_card_drag_moves_the_layer_through_layer_move_mode() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    drag = RowDrag(SimpleNamespace(controls=controls))
    drag.begin(DRAG_MIXER, "layer_1")
    rows = controls.layer_rows
    assert rows.moving == "layer_1"
    spans = {"layer_1": (0.0, 40.0), "layer_2": (50.0, 90.0)}
    rows.drag_to("layer_1", spans, 80.0)
    assert list(controls.session.layer_z_order) == ["layer_2", "layer_1"]
    rows.cancel_move_mode()
    assert list(controls.session.layer_z_order) == ["layer_1", "layer_2"]


def test_split_refuses_blend_and_opacity_but_keeps_mute_and_solo() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.opacity_pct = 50
    before = layer.blend_mode
    controls.session.layout.mode = "split"
    controls.mixer.step_opacity("layer_1", 5)
    controls.mixer.set_opacity("layer_1", 90)
    controls.mixer.step_blend("layer_1", 1)
    assert layer.opacity_pct == 50 and layer.blend_mode == before
    controls.mixer.toggle_mute("layer_1")
    assert not layer.enabled
    controls.mixer.toggle_solo("layer_1")
    assert controls.session.solo_slot == "layer_1"


def test_mixer_card_is_inert_only_under_split() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    session.layout.mode = "stack"
    assert not row_inert(controls.build_view_state(paused=True), _CARD)
    session.layout.mode = "split"
    assert row_inert(controls.build_view_state(paused=True), _CARD)
    session.layers["layer_1"].placed = True
    assert not row_inert(controls.build_view_state(paused=True), _CARD)


def test_a_placed_layer_keeps_blend_and_opacity_in_split() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    session.layout.mode = "split"
    placed, region = session.layers["layer_1"], session.layers["layer_2"]
    placed.placed = True
    for layer in (placed, region):
        layer.opacity_pct, layer.blend_mode = 50, "screen"
    controls.mixer.step_opacity("layer_1", 5)
    assert placed.opacity_pct == 55
    assert controls.mixer.set_all_refusal() is None
    controls.mixer.set_opacity_all(75)
    controls.mixer.set_blend_all("solid")
    assert (placed.opacity_pct, placed.blend_mode) == (75, "solid")
    assert (region.opacity_pct, region.blend_mode) == (50, "screen")
    assert controls.mixer.shared_opacity() == 75
    placed.locked = True
    assert controls.mixer.set_all_refusal() is not None


@pytest.mark.parametrize("mode", ("stack", "split"))
@pytest.mark.parametrize("locked", (False, True))
def test_a_double_click_on_a_card_opens_the_layers_page(mode: str, locked: bool) -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    session.layout.mode = mode
    session.mixer_locked = session.layers["layer_2"].locked = locked
    controls.navigator.select("mixer")
    assert apply_field_double_click(
        controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_2")
    )
    assert controls.shell_focus.selected_id == layer_node_id("layer_2")
    assert controls.inline_edit.text_target is None


@pytest.mark.parametrize("locked", (False, True))
def test_a_double_click_on_the_split_card_opens_split_screen(locked: bool) -> None:
    controls = make_controls(("layer_1",))
    controls.session.layout.mode = "split"
    controls.session.mixer_locked = locked
    controls.navigator.select("mixer")
    assert apply_field_double_click(controls, RowDescriptor(RowKind.MIXER_SPLIT))
    assert controls.shell_focus.selected_id == SPLIT_SCREEN_PAGE_ID


def test_output_row_opens_washout_guards_whether_or_not_they_act() -> None:
    from cleave.viz.row_spec import row_spec

    controls = make_controls(("layer_1",))
    action = row_spec(RowKind.MIXER_OUTPUT).apply_action
    assert action is not None
    for mode in ("split", "stack"):
        controls.session.layout.mode = mode
        controls.navigator.select("mixer")
        action(controls, RowDescriptor(RowKind.MIXER_OUTPUT))
        assert controls.shell_focus.selected_id == "mixer.washout_guards"


def test_limiter_figures_read_as_the_opacity_taken_off() -> None:
    assert cut_text(0.0) == "0%"
    assert cut_text(0.004) == "0%"
    assert cut_text(0.28) == "-28%"
    assert limiter_text(OutputReading()) == LIMITER_OFF
    assert limiter_text(OutputReading(cut=0.5, cut_figure=0.276)) == "-28%"


def test_audio_gain_handle_maps_the_meter_and_snaps() -> None:
    assert gain_at(100.0, 200.0, 100.0) == 0.0
    assert gain_at(100.0, 200.0, 200.0) == 2.5
    assert gain_at(100.0, 200.0, 400.0) == 5.0
    assert gain_at(100.0, 200.0, 50.0) == 0.0
    assert gain_at(100.0, 200.0, 162.0) == 1.55
    assert gain_fraction(1.5) == 0.3
    assert gain_fraction(9.0) == 1.0


def test_audio_gain_tooltip_names_the_gain() -> None:
    assert gain_tooltip(1.5) == "Audio gain: 1.50"


def test_audio_gain_holds_under_locks_but_not_under_split() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    controls.session.layout.mode = "split"
    controls.mixer.set_audio_gain("layer_1", 2.25)
    assert layer.audio_gain == 2.25
    controls.session.mixer_locked = True
    controls.mixer.set_audio_gain("layer_1", 3.0)
    assert layer.audio_gain == 2.25
    controls.session.mixer_locked = False
    layer.locked = True
    controls.mixer.set_audio_gain("layer_1", 3.0)
    assert layer.audio_gain == 2.25


def test_mix_blend_clamps_and_holds_under_locks_but_not_under_split() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    assert layer.mix_blend_pct == 0
    controls.session.layout.mode = "split"
    controls.mixer.set_mix_blend("layer_1", 25)
    assert layer.mix_blend_pct == 25
    controls.mixer.set_mix_blend("layer_1", 250)
    assert layer.mix_blend_pct == 100
    controls.mixer.set_mix_blend("layer_1", -5)
    assert layer.mix_blend_pct == 0
    controls.session.mixer_locked = True
    controls.mixer.set_mix_blend("layer_1", 40)
    assert layer.mix_blend_pct == 0
    controls.session.mixer_locked = False
    layer.locked = True
    controls.mixer.set_mix_blend("layer_1", 40)
    assert layer.mix_blend_pct == 0


def test_a_on_a_card_shows_and_hides_the_audio_line() -> None:
    controls = make_controls(("layer_1",))
    assert controls.session.mixer_audio_line is False
    press_layer_row(controls, _CARD, keydown(pygame.K_a))
    assert controls.session.mixer_audio_line is True
    press_layer_row(controls, _CARD, keydown(pygame.K_a))
    assert controls.session.mixer_audio_line is False


def test_audio_line_adds_a_third_line_only_under_stack() -> None:
    in_split = False
    state = SimpleNamespace(
        mixer_audio_line=False, layer_in_split=lambda _slot: in_split
    )
    output = RowDescriptor(RowKind.MIXER_OUTPUT)
    assert not mixer_card_three_line(state, _CARD)
    state.mixer_audio_line = True
    assert mixer_card_three_line(state, _CARD)
    assert not mixer_card_three_line(state, output)
    in_split = True
    assert not mixer_card_three_line(state, _CARD)


def test_mix_tooltip_names_the_share() -> None:
    assert mix_tooltip(15) == "Mix blend: 15% of the full mix on top of the stem"


def test_opacity_tooltip_names_the_opacity_and_the_playhead_level() -> None:
    assert opacity_tooltip(None, 60) == "Opacity: 60%"
    assert opacity_tooltip(30, 60) == "Opacity: 60% (30% at the playhead)"
    assert opacity_tooltip(60, 60) == "Opacity: 60%"


def test_light_meter_tooltip_adds_the_max_hold_once_there_is_one() -> None:
    from cleave.viz.shell_inspector_mixer import light_meter_tooltip

    assert light_meter_tooltip("Light", 0.0) == "Light"
    assert light_meter_tooltip("Light", 0.874) == (
        "Light; max 87% (right-click to reset)"
    )


def test_audio_meter_tooltip_says_when_it_is_over_full_scale() -> None:
    from cleave.viz.shell_inspector_mixer import audio_meter_tooltip

    assert audio_meter_tooltip(False) == "How loud this layer's stem is"
    assert audio_meter_tooltip(True) == "How loud this layer's stem is (over full scale)"
