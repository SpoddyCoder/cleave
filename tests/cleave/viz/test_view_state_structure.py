"""Tests for TuningViewStateBuilder structure signature and cache."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from cleave.layer_order import POST_FX_LINE
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.navigator import (
    TEXT_PAGE_ANIMATION,
    TEXT_PAGE_PLACEMENT,
    text_page_node_id,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_present_renderers import row_value_color_for
from cleave.viz.row_spec import row_available
from cleave.viz.session import set_layer_order
from cleave.viz.theme import palette
from cleave.viz.tuning_view_state import view_state_structure_signature
from tests.support.text_cards import (
    CARD_1,
    add_cards,
    card,
    put_text_layers,
    text_clip,
    text_layer,
)
from tests.support.viz import make_controls
from tests.support.preset_list import entries


def test_structure_signature_stable_for_fps_and_focus() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_a = view_state_structure_signature(
        session, config_save)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    sig_b = view_state_structure_signature(
        session, config_save)
    assert sig_a == sig_b

    assert view_state_structure_signature(
        session, config_save) == sig_a


def test_layer_expand_flags_absent_from_structure_signature() -> None:
    controls = make_controls(("layer_1",))
    sig = view_state_structure_signature(
        controls.session, controls._config_save)
    layer = json.loads(sig)["layers"]["layer_1"]
    for flag in (
        "expanded",
        "effects_expanded",
        "compositing_expanded",
        "preset_list_expanded",
        "preset_switching_expanded",
    ):
        assert flag not in layer


def test_structure_signature_invalidates_on_layer_z_order() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(
        session, config_save)
    session.layer_order.remove("layer_2")
    del session.layers["layer_2"]
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_preset_navigation() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    config_save = controls._config_save
    sig_before = view_state_structure_signature(
        session, config_save)
    layer.playlist.next()
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_text_layers() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    seen = [view_state_structure_signature(session, controls._config_save)]
    off = text_layer(enabled=False)
    for layers in (
        [text_layer()],
        [off],
        [replace(off, clips=(text_clip(0.0, 1.0, "hi"),))],
        [text_layer(text_clip(0.0, 1.0, "hi", "Name"))],
        [text_layer(text_clip(0.0, 1.0, "hi"), animation_type="slide")],
        [text_layer(layer_id="text_2")],
    ):
        put_text_layers(session, layers)
        signature = view_state_structure_signature(session, controls._config_save)
        assert signature not in seen
        seen.append(signature)


def test_structure_signature_unchanged_when_notification_shows() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(session, config_save)
    controls.show_notification("Saved")
    controls._notification_host.set_persistent("No presets in bed roles folder")
    sig_after = view_state_structure_signature(session, config_save)
    view_after = controls.build_view_state(paused=False)
    assert sig_before == sig_after
    assert view_after.notification_message == "Saved"
    assert (
        view_after.persistent_notification_message
        == "No presets in bed roles folder"
    )


def test_reused_structure_keeps_focus() -> None:
    controls = make_controls(("layer_1",))
    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    view_a = controls.build_view_state(paused=False, fps=30.0)
    view_b = controls.build_view_state(paused=True, fps=60.0, position_sec=42.0)
    assert view_a.focus_descriptor == view_b.focus_descriptor
    assert view_a.focus_descriptor == RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")


def test_builder_patches_highlight_rolloff_curve_without_structure_rebuild() -> None:
    controls = make_controls(("layer_1",))
    builder = controls._view_state
    session = controls.session
    session.layout.highlight_rolloff.curve = "rolloff"

    view_a = builder.build(paused=False)
    structure = builder._structure
    assert view_a.layout.highlight_rolloff.curve == "rolloff"

    session.layout.highlight_rolloff.curve = "smoothstep"
    view_b = builder.build(paused=False)
    assert builder._structure is structure
    assert view_b.layout.highlight_rolloff.curve == "smoothstep"


def test_structure_signature_ignores_timeline_panel_open() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.timeline.panel_open = False
    sig_before = view_state_structure_signature(
        session, config_save)
    session.timeline.panel_open = True
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before == sig_after
    timeline = json.loads(sig_after)["timeline"]
    for flag in (
        "panel_open",
        "beat_bar_grid_expanded",
        "cuts_expanded",
        "timeline_presets_expanded",
        "expanded",
    ):
        assert flag not in timeline


def test_structure_signature_invalidates_on_render_hdr_format() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_sdr = view_state_structure_signature(session, config_save)
    session.project.render.format = "sdr10"
    assert view_state_structure_signature(session, config_save) == sig_sdr
    session.project.render.format = "hlg"
    assert view_state_structure_signature(session, config_save) != sig_sdr


def test_structure_signature_invalidates_on_highlight_rolloff_enabled() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.layout.highlight_rolloff.enabled = True
    sig_before = view_state_structure_signature(
        session, config_save)
    session.layout.highlight_rolloff.enabled = False
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_mirror_mode() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(session, config_save)
    session.post_fx.mirror.mode = "kaleidoscope"
    sig_after = view_state_structure_signature(session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_animation_type() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    session = controls.session
    config_save = controls._config_save
    card(session).animation_type = "fade"
    sig_before = view_state_structure_signature(
        session, config_save)
    card(session).animation_type = "slide"
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_when_the_last_title_goes() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    session, config_save = controls.session, controls._config_save
    before = view_state_structure_signature(session, config_save)
    card(session).title = "Another"
    assert view_state_structure_signature(session, config_save) == before
    card(session).title = ""
    assert view_state_structure_signature(session, config_save) != before


def test_wrap_width_row_stays_and_dims_while_wrap_is_off() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    desc = RowDescriptor(RowKind.TEXT_LAYER_WRAP_WIDTH, text_layer=CARD_1)
    controls.text_layers.layer("card_1").set_enabled(True)
    for on, colour in ((False, palette().disabled), (True, palette().value)):
        controls.text_layers.layer("card_1").set_wrap(on)
        state = controls.build_view_state(paused=False)
        assert desc.kind in _inspector_kinds(state, text_page_node_id(CARD_1, TEXT_PAGE_PLACEMENT))
        assert row_available(state, desc) is on
        assert row_value_color_for(state, desc) == colour


def _inspector_kinds(state, node_id: str) -> list[RowKind]:
    rows = build_inspector_rows(state, node_id)
    return [row.descriptor.kind for row in rows if row.descriptor is not None]


def test_builder_rebuilds_layout_when_animation_type_changes() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    session = controls.session
    card(session).animation_type = "fade"
    view_fade = controls.build_view_state(paused=False)
    node = text_page_node_id(CARD_1, TEXT_PAGE_ANIMATION)
    fade_page = _inspector_kinds(view_fade, node)
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION not in fade_page
    fade_structure = controls._view_state._structure

    card(session).animation_type = "slide"
    view_slide = controls.build_view_state(paused=False)
    slide_page = _inspector_kinds(view_slide, node)
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION in slide_page
    assert controls._view_state._structure is not fade_structure


def test_structure_signature_invalidates_on_chroma_boost_enabled() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.layout.chroma_boost.enabled = True
    sig_before = view_state_structure_signature(
        session, config_save)
    session.layout.chroma_boost.enabled = False
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_builder_rebuilds_layout_when_highlight_rolloff_enabled_changes() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    session.layout.highlight_rolloff.enabled = True
    builder = controls._view_state

    view_on = builder.build(paused=False)
    on_page = _inspector_kinds(view_on, "mixer.washout_guards")
    assert RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD in on_page
    on_structure = builder._structure

    session.layout.highlight_rolloff.enabled = False
    view_off = builder.build(paused=False)
    assert builder._structure is not on_structure
    assert RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD not in _inspector_kinds(
        view_off, "mixer.washout_guards"
    )


def test_structure_signature_invalidates_on_preset_switching_trigger() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.layers["layer_1"].preset_switching = "on"
    session.layers["layer_1"].preset_switching_trigger = "timer"
    sig_timer = view_state_structure_signature(
        session, config_save)
    session.layers["layer_1"].preset_switching_trigger = "projectm"
    sig_projectm = view_state_structure_signature(
        session, config_save)
    assert sig_timer != sig_projectm
    session.layers["layer_1"].preset_switching_trigger = "timeline"
    sig_timeline = view_state_structure_signature(
        session, config_save)
    assert sig_projectm != sig_timeline
    session.layers["layer_1"].preset_switching = "off"
    session.layers["layer_1"].preset_switching_trigger = "off"
    sig_off = view_state_structure_signature(
        session, config_save)
    assert sig_timeline != sig_off


def test_structure_signature_invalidates_on_hard_cut_enabled() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "projectm"
    layer.hard_cut_enabled = True
    sig_on = view_state_structure_signature(
        session, config_save)
    layer.hard_cut_enabled = False
    sig_off = view_state_structure_signature(
        session, config_save)
    assert sig_on != sig_off


def test_structure_signature_invalidates_on_switching_paused() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    layer = session.layers["layer_1"]
    sig_before = view_state_structure_signature(
        session, config_save)
    layer.switching_paused = True
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_builder_mirrors_switching_paused_into_inspector() -> None:
    from unittest.mock import MagicMock

    from cleave.viz.layer import StemLayer

    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    stem = MagicMock(spec=StemLayer)
    stem.pm = MagicMock(failed_presets={}, failure_revision=0)
    stem.switching_paused = False
    stem.auto_preset_path = None
    stem.preset_rotation = None
    stem.projectm_playlist = None
    stem.resume_list_index = None
    stem.playlist = layer.playlist
    controls._view_state._layers_by_slot = {"layer_1": stem}

    from cleave.viz.inspector import build_inspector_rows
    from cleave.viz.navigator import layer_page_node_id

    def inspector_commands(view: object) -> set[str]:
        rows = build_inspector_rows(
            view, layer_page_node_id("layer_1", "milkdrop_preset")
        )
        return {command for row in rows for command in row.command_ids}

    hidden = controls.build_view_state(paused=False)
    assert "layers.resume_switching" not in inspector_commands(hidden)
    assert session.layers["layer_1"].switching_paused is False

    stem.switching_paused = True
    shown = controls.build_view_state(paused=False)
    assert session.layers["layer_1"].switching_paused is True
    assert "layers.resume_switching" in inspector_commands(shown)


def test_structure_signature_invalidates_on_auto_preset_path() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    layer = session.layers["layer_1"]
    sig_before = view_state_structure_signature(
        session, config_save)
    layer.auto_preset_path = layer.playlist.paths[1].resolve()
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_builder_shows_auto_preset_in_file_row_only() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    root = controls._view_state.preset_root
    bed = root / "roles" / "bed"
    pulse = root / "roles" / "pulse"
    bed.mkdir(parents=True, exist_ok=True)
    pulse.mkdir(parents=True, exist_ok=True)
    bed_a = bed / "bed-a.milk"
    bed_b = bed / "bed-b.milk"
    pulse_a = pulse / "pulse-a.milk"
    for path in (bed_a, bed_b, pulse_a):
        path.write_text("milk", encoding="utf-8")

    view_browse = controls.build_view_state(paused=False)
    browse_dir_label = view_browse.tracks["layer_1"].preset_dir_label
    assert "roles/" not in browse_dir_label

    layer.auto_preset_path = bed_b.resolve()
    view_bed = controls.build_view_state(paused=False)
    assert view_bed.tracks["layer_1"].preset_dir_label == browse_dir_label
    assert view_bed.tracks["layer_1"].preset_label == "bed-b.milk"
    assert view_bed.tracks["layer_1"].preset_position == "2/2"

    layer.auto_preset_path = pulse_a.resolve()
    view_pulse = controls.build_view_state(paused=False)
    assert view_pulse.tracks["layer_1"].preset_dir_label == browse_dir_label
    assert view_pulse.tracks["layer_1"].preset_label == "pulse-a.milk"
    assert view_pulse.tracks["layer_1"].preset_position == "1/1"
    # Browse playlist unchanged (config stays clean).
    assert layer.playlist.index == 0


def test_builder_shows_off_root_auto_preset_without_crashing(
    tmp_path: Path,
) -> None:
    """Playing an off-root preset copy must not break directory display."""
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    browse_dir_label = controls.build_view_state(paused=False).tracks[
        "layer_1"
    ].preset_dir_label

    user_dir = tmp_path / "presets"
    user_dir.mkdir()
    playing = user_dir / "copied.milk"
    playing.write_text("milk", encoding="utf-8")
    layer.auto_preset_path = playing.resolve()

    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_dir_label == browse_dir_label
    assert view.tracks["layer_1"].preset_label.startswith("copied.milk")


def test_builder_syncs_playing_list_preset_from_projectm_position() -> None:
    from unittest.mock import MagicMock

    from cleave.viz.layer import StemLayer

    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "projectm"
    a = Path("/tmp/presets/list-a.milk").resolve()
    b = Path("/tmp/presets/list-b.milk").resolve()
    layer.preset_list = entries(str(a), str(b))
    layer.auto_preset_path = a

    stem = MagicMock(spec=StemLayer)
    stem.pm = MagicMock(failed_presets={}, failure_revision=0)
    stem.switching_paused = False
    stem.auto_preset_path = a
    stem.preset_rotation = None
    playlist = MagicMock()
    playlist.get_position.return_value = 1
    playlist.item.side_effect = lambda index: (a, b)[index]
    stem.projectm_playlist = playlist
    controls._view_state._layers_by_slot = {"layer_1": stem}

    view = controls.build_view_state(paused=False)
    assert session.layers["layer_1"].auto_preset_path == b
    assert view.tracks["layer_1"].active_preset_list_index == 1


def test_structure_signature_invalidates_on_song_marker_count() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(
        session, config_save)
    session.song_markers.times = [10.0, 20.0]
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_layout_type() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.layout.pattern = "strips"
    sig_before = view_state_structure_signature(
        session, config_save)
    session.layout.pattern = "plasma"
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_guards_act() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    session.layout.mode = "split"
    session.layers["layer_1"].in_split = False
    set_layer_order(session, [POST_FX_LINE, "layer_2", "layer_1"])
    assert not session.guards_act
    before = view_state_structure_signature(session, controls._config_save)
    session.layout.split_blend_mode = "cover"
    assert session.guards_act
    assert before != view_state_structure_signature(session, controls._config_save)


def test_layout_seed_row_only_for_plasma() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    builder = controls._view_state
    session.layout.mode = "split"

    for mask_type in ("strips", "bars", "radial", "checker"):
        session.layout.pattern = mask_type
        view = builder.build(paused=False)
        page = _inspector_kinds(view, "split_screen")
        assert RowKind.LAYOUT_DENSITY in page
        assert RowKind.LAYOUT_SEED not in page

    session.layout.pattern = "plasma"
    view_plasma = builder.build(paused=False)
    plasma = _inspector_kinds(view_plasma, "split_screen")
    assert RowKind.LAYOUT_SEED in plasma
    assert RowKind.LAYOUT_DENSITY in plasma


def test_structure_signature_invalidates_on_hard_cut_fades_enabled() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.timeline.hard_cut_fades.enabled = False
    sig_before = view_state_structure_signature(
        session, config_save)
    session.timeline.hard_cut_fades.enabled = True
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_soft_cut_fades_enabled() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.timeline.soft_cut_fades.enabled = False
    sig_before = view_state_structure_signature(
        session, config_save)
    session.timeline.soft_cut_fades.enabled = True
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_visual_limiter_enabled() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.layout.limiter.enabled = True
    sig_before = view_state_structure_signature(
        session, config_save)
    session.layout.limiter.enabled = False
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_omits_expand_flags() -> None:
    controls = make_controls(("layer_1",))
    sig = view_state_structure_signature(
        controls.session, controls._config_save)
    payload = json.loads(sig)
    assert payload["settings"] == {"editor_mode": controls.session.settings.editor_mode}
    assert payload["project"] == {"render_hdr": False}
    for flag in (
        "editor_window_expanded",
        "ui_expanded",
        "latency_compensation_expanded",
        "milkdrop_expanded",
        "compositor_expanded",
        "render_expanded",
        "title_expanded",
        "body_expanded",
        "animation_expanded",
        "highlight_rolloff_expanded",
        "chroma_boost_expanded",
        "limiter_expanded",
    ):
        assert flag not in sig


def test_song_marker_items_stay_on_the_inspector() -> None:
    from cleave.viz.inspector import build_inspector_rows

    controls = make_controls(("layer_1",))
    session = controls.session
    session.timeline.panel_open = True
    session.song_markers.times = [8.0, 32.5, 64.0]
    view = controls.build_view_state(paused=False)
    rows = build_inspector_rows(view, "timeline.song_markers")
    items = [
        row.descriptor
        for row in rows
        if row.descriptor is not None
        and row.descriptor.kind == RowKind.SONG_MARKER_ITEM
    ]
    assert [desc.marker_index for desc in items] == [0, 1, 2]

def test_builder_appends_curation_markers_without_structure_change(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    library = controls.library
    layer = session.layers["layer_1"]
    current = layer.playlist.current
    assert current is not None
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("current milk", encoding="utf-8")
    user_path = tmp_path / "user.milk"
    user_path.parent.mkdir(parents=True, exist_ok=True)
    user_path.write_text("milk", encoding="utf-8")
    layer.preset_list = entries(str(user_path))

    sig_before = view_state_structure_signature(
        session, config_save)
    view_before = controls.build_view_state(paused=False)
    block_before = view_before.tracks["layer_1"]
    assert block_before.preset_label == "preset-0.milk"
    assert block_before.preset_position == "1/3"
    assert block_before.preset_markers == ""
    assert block_before.preset_list_labels == ["user.milk"]

    library.set_favourite(current, True)
    library.set_favourite(user_path, True)
    library.set_blacklisted(user_path, True)

    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before == sig_after

    view_after = controls.build_view_state(paused=False)
    block_after = view_after.tracks["layer_1"]
    assert block_after.preset_label == "preset-0.milk"
    assert block_after.preset_markers == "[F]"
    # List entries never show [L]: they are in the list by definition.
    assert block_after.preset_list_labels == ["user.milk"]
    assert block_after.preset_list_markers == ["[F] [B]"]


def test_builder_highlights_a_list_entry_previewed_from_its_original() -> None:
    from cleave.preset_list_entry import PresetListEntry

    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    current = layer.playlist.current
    assert current is not None
    layer.preset_list = [
        PresetListEntry("/tmp/projects/my-track/presets/other.milk"),
        PresetListEntry(
            "/tmp/projects/my-track/presets/copy_2.milk",
            source=str(current.resolve()),
        ),
    ]
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].active_preset_list_index == 1
    assert view.tracks["layer_1"].preset_list_labels == [
        "other.milk",
        current.name,
    ]


def test_builder_marks_current_preset_in_this_layers_preset_list(tmp_path: Path) -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    config_save = controls._config_save
    library = controls.library
    layer_1 = session.layers["layer_1"]
    layer_2 = session.layers["layer_2"]
    current = layer_1.playlist.current
    assert current is not None
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("milk", encoding="utf-8")
    current_name = current.name

    listed = tmp_path / current_name
    listed.parent.mkdir(parents=True, exist_ok=True)
    listed.write_text("milk", encoding="utf-8")

    # Listed on another layer only: no [L] here.
    layer_2.preset_list = entries(str(listed))
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_markers == ""
    assert view.tracks["layer_2"].preset_list_markers == [""]

    layer_1.preset_list = entries(str(listed))
    sig_before = view_state_structure_signature(session, config_save)
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_label == current_name
    assert view.tracks["layer_1"].preset_markers == "[L]"

    library.set_favourite(current, True)
    assert view_state_structure_signature(session, config_save) == sig_before
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_markers == "[F] [L]"
    assert view.tracks["layer_1"].preset_list_markers == ["[F]"]

    session.settings.editor_mode = "preset_curation"
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_markers == "[F]"


def test_builder_caches_preset_list_base_labels(monkeypatch, tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    user_path = tmp_path / "user.milk"
    user_path.parent.mkdir(parents=True, exist_ok=True)
    user_path.write_text("milk", encoding="utf-8")
    layer.preset_list = entries(str(user_path))

    calls: list[int] = []
    original = __import__(
        "cleave.viz.user_presets", fromlist=["preset_list_display_names"]
    ).preset_list_display_names

    def counting_display_names(paths: list[str]) -> list[str]:
        calls.append(1)
        return original(paths)

    monkeypatch.setattr(
        "cleave.viz.tuning_view_state.preset_list_display_names",
        counting_display_names,
    )

    view_first = controls.build_view_state(paused=False)
    view_second = controls.build_view_state(paused=False)
    assert view_first.tracks["layer_1"].preset_list_labels == ["user.milk"]
    assert view_second.tracks["layer_1"].preset_list_labels == ["user.milk"]
    assert calls == [1]

    controls.library.set_favourite(user_path, True)
    view_marked = controls.build_view_state(paused=False)
    assert view_marked.tracks["layer_1"].preset_list_labels == ["user.milk"]
    assert view_marked.tracks["layer_1"].preset_list_markers == ["[F]"]
    assert calls == [1]


def test_structure_signature_invalidates_on_preset_list_change() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    layer = session.layers["layer_1"]
    sig_before = view_state_structure_signature(
        session, config_save)
    layer.preset_list = entries("/tmp/a.milk")
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_structure_signature_uses_digest_not_full_paths() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    long_path = "/tmp/projects/my-track/very-long-directory-name/preset.milk"
    layer.preset_list = entries(long_path)
    sig = view_state_structure_signature(
        session, controls._config_save)
    assert long_path not in sig
    assert '"digest"' in sig
    assert '"len":1' in sig.replace(" ", "")


def test_structure_signature_stable_for_long_preset_list() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    layer = session.layers["layer_1"]
    layer.preset_list = entries(f"/tmp/preset-{i}.milk" for i in range(40))
    sig_a = view_state_structure_signature(
        session, config_save)
    sig_b = view_state_structure_signature(
        session, config_save)
    assert sig_a == sig_b


def test_builder_caches_labels_across_idle_builds(monkeypatch) -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_list = entries(f"/tmp/preset-{i}.milk" for i in range(40))

    calls: list[int] = []
    original = __import__(
        "cleave.viz.user_presets", fromlist=["preset_list_display_names"]
    ).preset_list_display_names

    def counting_display_names(paths: list[str]) -> list[str]:
        calls.append(1)
        return original(paths)

    monkeypatch.setattr(
        "cleave.viz.tuning_view_state.preset_list_display_names",
        counting_display_names,
    )

    controls.build_view_state(paused=False)
    controls.build_view_state(paused=False)
    assert calls == [1]


def test_session_mutation_visible_on_next_view_state() -> None:
    controls = make_controls(("layer_1",))
    runtime = controls.session.layers["layer_1"]
    first = controls.build_view_state(paused=False)
    assert first.tracks["layer_1"].runtime is runtime
    runtime.opacity_pct = 22
    second = controls.build_view_state(paused=False)
    assert second.tracks["layer_1"].runtime is runtime
    assert second.tracks["layer_1"].runtime.opacity_pct == 22


def test_structure_signature_invalidates_on_selected_clip() -> None:
    from cleave.timeline import SlotCue, TimelineLane

    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    tl = session.timeline
    tl.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[SlotCue(t=10.0, level=1.0), SlotCue(t=20.0, level=0.0)],
    )
    none = view_state_structure_signature(session, config_save)
    tl.clip_selection = ClipSelection.only("layer_1", 10.0)
    selected = view_state_structure_signature(session, config_save)
    assert selected != none
    # A selection that names no clip shows no clip rows.
    tl.clip_selection = ClipSelection.only("layer_1", 20.0)
    assert view_state_structure_signature(session, config_save) == none


def test_structure_signature_invalidates_on_clip_multi_select() -> None:
    from cleave.timeline import SlotCue, TimelineLane

    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    tl = session.timeline
    tl.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(t=10.0, level=1.0),
            SlotCue(t=20.0, level=0.0),
            SlotCue(t=30.0, level=1.0),
            SlotCue(t=40.0, level=0.0),
        ],
    )
    tl.clip_selection = ClipSelection.only("layer_1", 10.0)
    single = view_state_structure_signature(session, config_save, duration_sec=100.0)
    tl.clip_selection = ClipSelection.of((("layer_1", 10.0), ("layer_1", 30.0)))
    several = view_state_structure_signature(session, config_save, duration_sec=100.0)
    assert several != single


def test_preset_position_counts_within_browsed_collection(tmp_path: Path) -> None:
    from cleave.preset_playlist import playlist_at_collection

    controls = make_controls(("layer_1",))
    library = controls.library
    pack = tmp_path / "pack"
    pack.mkdir()
    for name in ("a", "b", "c"):
        (pack / f"{name}.milk").write_text(name, encoding="utf-8")
    library.index(tmp_path)
    fav = (pack / "b.milk").resolve()
    library.set_favourite(fav, True)
    library.set_blacklisted((pack / "c.milk").resolve(), True)
    layer = controls.session.layers["layer_1"]

    for collection in ("all_favourites", "blacklisted"):
        layer.playlist = playlist_at_collection(
            collection, current_dir=pack, catalog=library
        )
        layer.auto_preset_path = layer.playlist.current
        controls._view_state._structure = None
        block = controls.build_view_state(paused=False).tracks["layer_1"]
        assert block.preset_position == "1/1", collection


def test_structure_signature_invalidates_on_preset_list_reorder_in_place() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    layer = session.layers["layer_1"]
    layer.preset_list = entries("/tmp/a.milk", "/tmp/b.milk")
    sig_before = view_state_structure_signature(session, config_save)
    layer.preset_list[:] = entries("/tmp/b.milk", "/tmp/a.milk")
    sig_after = view_state_structure_signature(session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_preset_folder_change() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    playlist = session.layers["layer_1"].playlist
    sig_before = view_state_structure_signature(session, config_save)
    # Same folder and count, one file renamed on a rescan.
    playlist.paths = playlist.paths[:-1] + (playlist.current_dir / "renamed.milk",)
    sig_after = view_state_structure_signature(session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_stem_hold_unit() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    session.timeline.stem_snap = "marker"
    sig_before = view_state_structure_signature(session, config_save)
    session.timeline.stem_snap = "any"
    sig_after = view_state_structure_signature(session, config_save)
    assert sig_before != sig_after


def test_structure_signature_invalidates_on_layer_placed() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(session, config_save)
    session.layers["layer_1"].placed = True
    assert view_state_structure_signature(session, config_save) != sig_before


def test_structure_signature_invalidates_on_clips_selected_on_another_text_layer() -> None:
    controls = make_controls(("layer_1",))
    session, config_save = controls.session, controls._config_save
    put_text_layers(session, [
        text_layer(text_clip(1.0, 2.0, "a"), text_clip(3.0, 4.0, "b")),
        text_layer(text_clip(1.0, 2.0, "c"), layer_id="text_2"),
    ])
    first = ("text_layer:text_1", 1.0)
    session.timeline.clip_selection = ClipSelection.of(
        (first, ("text_layer:text_1", 3.0)), first
    )
    sig_before = view_state_structure_signature(session, config_save)
    session.timeline.clip_selection = ClipSelection.of(
        (first, ("text_layer:text_2", 1.0)), first
    )
    assert view_state_structure_signature(session, config_save) != sig_before
