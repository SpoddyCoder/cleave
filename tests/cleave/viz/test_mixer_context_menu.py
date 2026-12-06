"""Layout > Mixer column headings: the Set all to menu and the audio switch."""

from __future__ import annotations

from cleave.blend_modes import BLEND_MODES
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.mixer_context_menu import (
    AUDIO_LINE_LABEL,
    SET_ALL_LABEL,
    SET_ALL_OPACITIES,
    MixerColumn,
    mixer_heading_menu,
)
from tests.support.viz import make_controls

_SLOTS = ("layer_1", "layer_2", "layer_3")


def _submenu(controls, column: MixerColumn) -> ContextSubmenu:
    (entry,) = mixer_heading_menu(controls.mixer, column)()
    assert isinstance(entry, ContextSubmenu)
    assert entry.label == SET_ALL_LABEL
    return entry


def _pick(submenu: ContextSubmenu, label: str) -> ContextMenuItem:
    item = next(i for i in submenu.items if isinstance(i, ContextMenuItem) and i.label == label)
    item.run()
    return item


def test_blend_heading_lists_every_blend_mode_and_sets_every_layer() -> None:
    controls = make_controls(_SLOTS)
    submenu = _submenu(controls, MixerColumn.BLEND)
    assert tuple(item.label for item in submenu.items) == BLEND_MODES
    _pick(submenu, "multiply")
    assert {layer.blend_mode for layer in controls.session.layers.values()} == {"multiply"}
    checked = [item.label for item in _submenu(controls, MixerColumn.BLEND).items if item.checked]
    assert checked == ["multiply"]


def test_opacity_heading_lists_levels_low_to_high_and_sets_every_layer() -> None:
    controls = make_controls(_SLOTS)
    controls.session.layers["layer_2"].opacity_pct = 80
    submenu = _submenu(controls, MixerColumn.OPACITY)
    assert tuple(item.label for item in submenu.items) == tuple(f"{p}%" for p in SET_ALL_OPACITIES)
    assert SET_ALL_OPACITIES == (0, 25, 33, 50, 66, 75, 100)
    assert not any(item.checked for item in submenu.items)
    _pick(submenu, "33%")
    assert {layer.opacity_pct for layer in controls.session.layers.values()} == {33}


def test_set_all_skips_locked_layers() -> None:
    controls = make_controls(_SLOTS)
    layers = controls.session.layers
    layers["layer_2"].locked = True
    layers["layer_2"].opacity_pct = 70
    _pick(_submenu(controls, MixerColumn.OPACITY), "50%")
    assert [layers[s].opacity_pct for s in _SLOTS] == [50, 70, 50]


def test_set_all_is_off_with_a_hint_when_locked_or_split() -> None:
    controls = make_controls(_SLOTS)
    controls.session.layout.locked = True
    submenu = _submenu(controls, MixerColumn.BLEND)
    assert not submenu.enabled and submenu.hint
    controls.session.layout.locked = False
    controls.session.layout.mode = "split"
    submenu = _submenu(controls, MixerColumn.OPACITY)
    assert not submenu.enabled and submenu.hint
    controls.mixer.set_opacity_all(0)
    controls.mixer.set_blend_all("add")
    assert all(
        layer.opacity_pct != 0 and layer.blend_mode != "add"
        for layer in controls.session.layers.values()
    )


def test_audio_heading_menu_checks_and_toggles_the_audio_line() -> None:
    controls = make_controls(_SLOTS)
    (item,) = mixer_heading_menu(controls.mixer, MixerColumn.AUDIO)()
    assert isinstance(item, ContextMenuItem)
    assert item.label == AUDIO_LINE_LABEL
    assert item.checked is False
    item.run()
    assert controls.session.mixer_audio_line is True
    (item,) = mixer_heading_menu(controls.mixer, MixerColumn.AUDIO)()
    assert item.checked is True


def test_light_meter_menu_resets_one_meter_or_all() -> None:
    from cleave.viz.mixer_context_menu import (
        RESET_ALL_PEAKS_LABEL,
        RESET_PEAK_LABEL,
        light_meter_menu,
    )

    calls: list[str] = []
    meters = type(
        "Meters",
        (),
        {
            "reset_light_max": lambda self, slot: calls.append(slot),
            "reset_output_light_max": lambda self: calls.append("output"),
            "reset_all_light_max": lambda self: calls.append("all"),
        },
    )()
    one, every = light_meter_menu(meters, "layer_2")()
    assert (one.label, every.label) == (RESET_PEAK_LABEL, RESET_ALL_PEAKS_LABEL)
    one.run()
    every.run()
    output_one, _ = light_meter_menu(meters, None)()
    output_one.run()
    assert calls == ["layer_2", "all", "output"]
