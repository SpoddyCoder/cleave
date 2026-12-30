"""Tests for Generate's shuffled picks under the fill budget."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from cleave.layer_order import POST_FX_LINE
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_playlist import PresetPlaylist
from cleave.preset_screening.vet import Pick
from cleave.preset_traits import FillBand, band_lookup, fill_band, shipped_fill
from cleave.song_markers import SongMarker
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.fill_budget_spans import budget_bands
from cleave.viz.preset_list_populate import plan_repopulate
from cleave.viz.session import (
    LayerRuntime,
    TuningSession,
    set_layer_order,
)

_DUR = 60.0
_BANDS: dict[str, FillBand] = {"d": "mostly black", "m": "medium", "f": "full"}


def _band_of(path: Path) -> FillBand:
    return _BANDS[path.name[0]]


def _session(
    tmp: Path,
    lanes: dict[str, list[SlotCue]],
    *,
    names: tuple[str, ...] = ("d1", "d2", "m1", "m2", "f1", "f2"),
    trigger: str = "timeline",
) -> TuningSession:
    folder = tmp / "pack"
    folder.mkdir()
    for name in names:
        (folder / f"{name}.milk").write_text(name)
    session = TuningSession(
        layer_order=list(lanes),
        layers={
            slot: LayerRuntime(
                playlist=PresetPlaylist(current_dir=folder, paths=(), index=0),
                browse_floor=folder,
                stem="drums",
                follow_stem=False,
                preset_switching="on",
                preset_switching_trigger=trigger,  # type: ignore[arg-type]
            )
            for slot in lanes
        },
    )
    for slot, cues in lanes.items():
        session.timeline.lanes[slot] = TimelineLane(baseline=0.0, cues=cues)
    return session


def _bands(session: TuningSession, *, mode: str = "directory random", seed: int = 0, frame_fill="balanced"):
    plan = plan_repopulate(
        session,
        mode=mode,
        duration_sec=_DUR,
        rng=random.Random(seed),
        band_of=_band_of,
        frame_fill=frame_fill,
    )
    return {
        slot: [_band_of(e.source if isinstance(e, Pick) else e.file) for e in entries]
        for slot, entries in plan.items()
    }


def _whole(role: str | None = None, level: float = 1.0) -> list[SlotCue]:
    return [SlotCue(t=0.0, level=level, role=role)]  # type: ignore[arg-type]


@pytest.mark.parametrize("seed", range(8))
def test_only_the_lead_goes_past_mostly_black(tmp_path: Path, seed: int) -> None:
    session = _session(tmp_path, {"layer_1": _whole("bed"), "layer_2": _whole("lead")})
    assert _bands(session, seed=seed) == {"layer_1": ["mostly black"], "layer_2": ["medium"]}


def test_without_roles_the_most_opaque_layer_leads(tmp_path: Path) -> None:
    session = _session(
        tmp_path, {"layer_1": _whole(level=1.0), "layer_2": _whole(level=0.5)}
    )
    assert _bands(session) == {"layer_1": ["medium"], "layer_2": ["mostly black"]}


@pytest.mark.parametrize("seed", range(8))
def test_a_preset_is_budgeted_past_its_own_clip(tmp_path: Path, seed: int) -> None:
    # Layer 1's preset plays on through a clip that continues it, into the
    # time layer 2 leads.
    session = _session(
        tmp_path,
        {
            "layer_1": [
                SlotCue(t=0.0, level=1.0, role="lead"),
                SlotCue(t=30.0, level=0.5, role="bed"),
            ],
            "layer_2": [SlotCue(t=35.0, level=1.0, role="lead")],
        },
    )
    assert _bands(session, seed=seed) == {"layer_1": ["medium"], "layer_2": ["mostly black"]}


def test_a_folder_without_the_band_gives_its_nearest(tmp_path: Path) -> None:
    session = _session(
        tmp_path,
        {"layer_1": _whole("bed"), "layer_2": _whole("lead")},
        names=("m1", "f1"),
    )
    assert _bands(session) == {"layer_1": ["medium"], "layer_2": ["medium"]}


def test_a_swap_comes_from_the_same_band(tmp_path: Path) -> None:
    session = _session(tmp_path, {"layer_1": _whole("bed"), "layer_2": _whole("lead")})
    plan = plan_repopulate(
        session,
        mode="directory random",
        duration_sec=_DUR,
        rng=random.Random(0),
        band_of=_band_of,
    )
    [pick] = plan["layer_1"]
    assert isinstance(pick, Pick)
    assert sorted(path.stem for path in pick.pool) == ["d1", "d2"]


def test_top_up_counts_the_kept_presets_where_they_play(tmp_path: Path) -> None:
    session = _session(tmp_path, {"layer_1": _whole("bed"), "layer_2": _whole("lead")})
    full = tmp_path / "pack" / "f1.milk"
    session.layers["layer_1"].preset_list = [PresetListEntry(str(full), str(full))]
    assert _bands(session, mode="top up") == {
        "layer_1": ["full"],
        "layer_2": ["mostly black"],
    }


@pytest.mark.parametrize("seed", range(8))
def test_timer_layers_leave_medium_to_the_one_that_leads_most(
    tmp_path: Path, seed: int
) -> None:
    session = _session(
        tmp_path, {"layer_1": _whole("lead"), "layer_2": _whole("bed")}, trigger="timer"
    )
    bands = _bands(session, seed=seed)
    assert set(bands["layer_1"]) == {"medium"}
    assert set(bands["layer_2"]) == {"mostly black"}


def test_split_multiply_and_folder_order_have_no_budget(tmp_path: Path) -> None:
    session = _session(tmp_path, {"layer_1": _whole("bed"), "layer_2": _whole("lead")})

    def seen(mode: str = "directory random") -> set[str]:
        return {
            band
            for seed in range(20)
            for bands in _bands(session, mode=mode, seed=seed).values()
            for band in bands
        }

    everything = set(_BANDS.values())
    session.layout.mode = "split"
    assert seen() == everything
    session.layout.mode = "stack"
    assert seen() == {"mostly black", "medium"}
    assert seen("directory sequential") == {"mostly black"}  # d1, first in the folder
    session.layers["layer_1"].blend_mode = "multiply"
    # Layer 2 now counts as playing alone.
    assert seen() == everything


def test_an_unmeasured_preset_counts_as_medium(tmp_path: Path) -> None:
    preset = tmp_path / "new.milk"
    band_of = band_lookup({"known": 0.9}, {preset: "new", tmp_path: "known"}.get)
    assert (band_of(preset), band_of(tmp_path / "gone.milk")) == ("medium", "medium")
    assert band_of(tmp_path) == "full"
    assert (fill_band(0.0), fill_band(1.0)) == ("mostly black", "full")


@pytest.mark.parametrize(
    ("frame_fill", "lead", "bed"),
    [
        ("airy", {"medium"}, {"mostly black"}),
        ("balanced", {"medium", "full"}, {"mostly black"}),
        ("full", {"medium", "full"}, {"medium"}),
        ("anything", set(_BANDS.values()), set(_BANDS.values())),
    ],
)
def test_frame_fill_sets_what_an_intense_drop_may_hold(
    tmp_path: Path, frame_fill, lead: set[str], bed: set[str]
) -> None:
    session = _session(tmp_path, {"layer_1": _whole("bed"), "layer_2": _whole("lead")})
    session.song_markers.markers = [SongMarker(0.0, "drop", "intense")]
    dealt = [_bands(session, seed=seed, frame_fill=frame_fill) for seed in range(30)]
    assert {band for bands in dealt for band in bands["layer_2"]} == lead
    assert {band for bands in dealt for band in bands["layer_1"]} == bed


def test_the_shipped_traits_cover_the_library_in_every_band() -> None:
    fill = shipped_fill()
    assert len(fill) > 10_000
    assert all(len(digest) == 32 and 0.0 <= value <= 1.0 for digest, value in fill.items())
    assert {fill_band(value) for value in fill.values()} == {"mostly black", "medium", "full"}


@pytest.mark.parametrize("placed", [True, False])
def test_a_layer_that_stands_apart_keeps_its_presets_and_is_out_of_the_budget(
    tmp_path: Path, placed: bool
) -> None:
    session = _session(tmp_path, {"a": _whole("lead"), "b": _whole("bed")})
    if placed:
        session.layers["b"].placed = True
    else:
        set_layer_order(session, ["b", POST_FX_LINE, "a"])
    budget = {"duration_sec": _DUR, "band_of": _band_of, "frame_fill": "airy", "kept": {}}
    bands = budget_bands(session, picked_slots=("a", "b"), **budget)  # type: ignore[arg-type]
    assert ("a", 0) in bands and ("b", 0) not in bands
    assert list(_bands(session)) == ["a"]
