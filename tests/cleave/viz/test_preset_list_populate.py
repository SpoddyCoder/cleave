"""Tests for preset list populate helpers."""

from __future__ import annotations

import random
from pathlib import Path
from unittest.mock import patch

from cleave.preset_library import PresetLibrary, preset_hash
from cleave.preset_playlist import PresetPlaylist, playlist_at_collection, playlist_at_dir
from cleave.timeline import SlotCue, TimelineLane
from cleave.preset_list_fill import needed_preset_count
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_screening.vet import Pick
from cleave.viz.preset_list_populate import (
    browse_pool,
    generate_pool,
    kept_list_for_clips,
    on_segment_populate_count,
    plan_repopulate,
    populate_from_directory,
    repopulate_folder_slots,
    repopulate_preset_lists,
    with_vetted_picks,
)
from cleave.viz.session import LayerRuntime, TuningSession


def _session(
    tmp: Path,
    *,
    timeline_enabled: bool = False,
    trigger: str = "timer",
    cues: tuple[SlotCue, ...] = (),
) -> TuningSession:
    browse = tmp / "presets" / "pack"
    browse.mkdir(parents=True)
    runtime = LayerRuntime(
        playlist=PresetPlaylist(current_dir=browse, paths=(), index=0),
        browse_floor=browse,
        stem="drums",
        preset_switching="on",
        preset_switching_trigger=trigger,  # type: ignore[arg-type]
    )
    session = TuningSession(layer_z_order=["layer_1"], layers={"layer_1": runtime})
    session.timeline.enabled = timeline_enabled
    if cues:
        session.timeline.lanes["layer_1"] = TimelineLane(baseline=0.0, cues=cues)
    return session


def test_needed_preset_count_timer_and_projectm() -> None:
    assert needed_preset_count(
        song_duration_sec=120.0, preset_duration=30.0, trigger="timer"
    ) == 4
    assert needed_preset_count(
        song_duration_sec=120.0, preset_duration=30.0, trigger="projectm"
    ) == 6
    assert needed_preset_count(
        song_duration_sec=10.0, preset_duration=30.0, trigger="timer"
    ) == 1


def test_populate_from_directory_timer_shuffles_all(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer")
    browse = session.layers["layer_1"].playlist.current_dir
    for name in ("a.milk", "b.milk", "c.milk"):
        (browse / name).write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        out = populate_from_directory(
            session,
            "layer_1",
            project_dir=tmp_path,
            order="random",
            rng=random.Random(0),
        )
    assert sorted(Path(path).name for path in out) == ["a.milk", "b.milk", "c.milk"]
    assert session.layers["layer_1"].preset_list == out
    # Seeded shuffle should not match sorted directory order.
    assert [Path(path).name for path in out] != ["a.milk", "b.milk", "c.milk"]


def test_populate_from_directory_sequential_keeps_sorted_order(
    tmp_path: Path,
) -> None:
    session = _session(tmp_path, trigger="timer")
    browse = session.layers["layer_1"].playlist.current_dir
    for name in ("c.milk", "a.milk", "b.milk"):
        (browse / name).write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        out = populate_from_directory(
            session,
            "layer_1",
            project_dir=tmp_path,
            order="sequential",
            rng=random.Random(0),
        )
    assert [Path(path).name for path in out] == ["a.milk", "b.milk", "c.milk"]


def test_populate_from_directory_sequential_respects_max_count(
    tmp_path: Path,
) -> None:
    session = _session(tmp_path, trigger="timer")
    browse = session.layers["layer_1"].playlist.current_dir
    for name in ("a.milk", "b.milk", "c.milk", "d.milk", "e.milk"):
        (browse / name).write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        out = populate_from_directory(
            session,
            "layer_1",
            project_dir=tmp_path,
            max_count=2,
            order="sequential",
            rng=random.Random(0),
        )
    assert [Path(path).name for path in out] == ["a.milk", "b.milk"]


def test_populate_from_directory_respects_max_count(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer")
    browse = session.layers["layer_1"].playlist.current_dir
    for name in ("a.milk", "b.milk", "c.milk", "d.milk", "e.milk"):
        (browse / name).write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        out = populate_from_directory(
            session,
            "layer_1",
            project_dir=tmp_path,
            max_count=2,
            order="random",
            rng=random.Random(0),
        )
    assert len(out) == 2
    assert len(set(out)) == 2


def test_populate_from_directory_timeline_trigger_one_per_segment(
    tmp_path: Path,
) -> None:
    session = _session(
        tmp_path,
        trigger="timeline",
        timeline_enabled=False,
        cues=(
            SlotCue(t=1.0, level=1.0),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0),
        ),
    )
    browse = session.layers["layer_1"].playlist.current_dir
    (browse / "a.milk").write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        out = populate_from_directory(
            session,
            "layer_1",
            project_dir=tmp_path,
            order="random",
            rng=random.Random(0),
        )
    assert len(out) == 2


def test_populate_from_directory_timeline_sequential_cycles_sorted(
    tmp_path: Path,
) -> None:
    session = _session(
        tmp_path,
        trigger="timeline",
        timeline_enabled=True,
        cues=(
            SlotCue(t=1.0, level=1.0),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0),
            SlotCue(t=4.0, level=0.0),
            SlotCue(t=5.0, level=1.0),
        ),
    )
    browse = session.layers["layer_1"].playlist.current_dir
    for name in ("b.milk", "a.milk"):
        (browse / name).write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        out = populate_from_directory(
            session,
            "layer_1",
            project_dir=tmp_path,
            order="sequential",
            rng=random.Random(0),
        )
    assert [Path(path).name for path in out] == ["a.milk", "b.milk", "a.milk"]


def test_repopulate_skips_layers_with_switching_off(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timeline", timeline_enabled=True)
    session.layers["layer_1"].preset_switching = "off"
    browse = session.layers["layer_1"].playlist.current_dir
    (browse / "a.milk").write_text("MILK")
    repopulate_preset_lists(
        session,
        mode="directory random",
        project_dir=tmp_path,
        duration_sec=60.0,
        rng=random.Random(0),
    )
    assert session.layers["layer_1"].preset_list == []


def test_repopulate_gives_a_timer_layer_the_presets_the_song_needs(
    tmp_path: Path,
) -> None:
    session = _session(tmp_path, trigger="timer", timeline_enabled=True)
    session.layers["layer_1"].preset_duration = 20.0
    browse = session.layers["layer_1"].playlist.current_dir
    for name in "abcdef":
        (browse / f"{name}.milk").write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        repopulate_preset_lists(
            session,
            mode="directory random",
            project_dir=tmp_path,
            duration_sec=60.0,
            rng=random.Random(0),
        )
    # 60 s of song at 20 s a preset.
    assert len(session.layers["layer_1"].preset_list) == 3


def test_repopulate_keep_leaves_a_timer_layers_list(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="projectm", timeline_enabled=True)
    a, b = PresetListEntry("a.milk"), PresetListEntry("b.milk")
    session.layers["layer_1"].preset_list = [a, b, a]
    repopulate_preset_lists(
        session,
        mode="keep",
        project_dir=tmp_path,
        duration_sec=60.0,
        rng=random.Random(0),
    )
    assert session.layers["layer_1"].preset_list == [a, b, a]


def test_populate_records_where_each_copy_came_from(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer")
    browse = session.layers["layer_1"].playlist.current_dir
    (browse / "a.milk").write_text("MILK")
    out = populate_from_directory(
        session, "layer_1", project_dir=tmp_path / "project", order="sequential"
    )
    assert [entry.source for entry in out] == [str((browse / "a.milk").resolve())]
    assert Path(out[0].path).parent == (tmp_path / "project" / "presets").resolve()


def test_kept_list_loops_its_presets_over_more_clips() -> None:
    a, b = PresetListEntry("a.milk"), PresetListEntry("b.milk")
    assert kept_list_for_clips([a, b], 5) == [a, b, a, b, a]
    # Fewer clips leave the rest as spares; repeats from a loop fold back.
    assert kept_list_for_clips([a, b, a, b, a], 1) == [a, b]
    assert kept_list_for_clips([], 3) == []


def test_repopulate_keep_loops_the_layers_own_list(tmp_path: Path) -> None:
    cues = tuple(SlotCue(t=float(t), level=1.0, cut="hard") for t in range(0, 50, 10))
    session = _session(tmp_path, trigger="timeline", timeline_enabled=True, cues=cues)
    a, b = PresetListEntry("a.milk"), PresetListEntry("b.milk")
    session.layers["layer_1"].preset_list = [a, b]
    repopulate_preset_lists(
        session,
        mode="keep",
        project_dir=tmp_path,
        duration_sec=60.0,
        rng=random.Random(0),
    )
    listed = session.layers["layer_1"].preset_list
    assert listed[:2] == [a, b]
    assert set(listed) == {a, b}
    assert len(listed) >= 2


def test_repopulate_keep_fills_an_empty_list_from_the_folder(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timeline", timeline_enabled=True)
    browse = session.layers["layer_1"].playlist.current_dir
    (browse / "a.milk").write_text("MILK")
    with patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: dest / src.name,
    ):
        repopulate_preset_lists(
            session,
            mode="keep",
            project_dir=tmp_path,
            duration_sec=60.0,
            rng=random.Random(0),
        )
    assert [Path(e).name for e in session.layers["layer_1"].preset_list] == ["a.milk"]


def _fake_copy():
    return patch(
        "cleave.viz.preset_list_populate.copy_with_dedup",
        side_effect=lambda dest, src: PresetListEntry(str(dest / src.name), str(src)),
    )


def test_top_up_adds_what_a_timer_layer_still_needs(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer", timeline_enabled=True)
    layer = session.layers["layer_1"]
    layer.preset_duration = 20.0
    browse = layer.playlist.current_dir
    for name in "abcdef":
        (browse / f"{name}.milk").write_text("MILK")
    kept = PresetListEntry("/project/presets/a.milk", str(browse / "a.milk"))
    layer.preset_list = [kept]
    with _fake_copy():
        repopulate_preset_lists(
            session,
            mode="top up",
            project_dir=tmp_path,
            duration_sec=60.0,
            rng=random.Random(0),
        )
    listed = layer.preset_list
    # 60 s at 20 s a preset: the kept one, then two new ones it does not hold.
    assert listed[0] == kept
    assert len(listed) == 3
    assert "a.milk" not in {Path(e.path).name for e in listed[1:]}


def test_top_up_gives_each_clip_left_over_a_new_preset(tmp_path: Path) -> None:
    cues = tuple(
        SlotCue(t=float(t + offset), level=level, cut="hard")
        for t in range(0, 40, 10)
        for offset, level in ((0, 1.0), (8, 0.0))
    )
    session = _session(tmp_path, trigger="timeline", timeline_enabled=True, cues=cues)
    layer = session.layers["layer_1"]
    browse = layer.playlist.current_dir
    (browse / "c.milk").write_text("MILK")
    a, b = PresetListEntry("a.milk"), PresetListEntry("b.milk")
    layer.preset_list = [a, b, a]
    clips = on_segment_populate_count(session, "layer_1")
    assert clips > 2
    with _fake_copy():
        repopulate_preset_lists(
            session,
            mode="top up",
            project_dir=tmp_path,
            duration_sec=60.0,
            rng=random.Random(0),
        )
    listed = layer.preset_list
    assert listed[:2] == [a, b]
    # A one-preset folder cycles to fill every clip left over.
    assert [Path(e.path).name for e in listed[2:]] == ["c.milk"] * (clips - 2)


def test_top_up_needs_no_folder_when_the_list_is_long_enough(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer", timeline_enabled=True)
    layer = session.layers["layer_1"]
    layer.preset_duration = 30.0
    layer.preset_list = [PresetListEntry("a.milk"), PresetListEntry("b.milk")]
    assert repopulate_folder_slots(session, mode="top up", duration_sec=60.0) == []
    assert repopulate_folder_slots(session, mode="keep", duration_sec=60.0) == []
    assert repopulate_folder_slots(
        session, mode="directory random", duration_sec=60.0
    ) == ["layer_1"]


def test_an_empty_list_takes_presets_from_the_folder(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer", timeline_enabled=True)
    for mode in ("keep", "top up"):
        assert repopulate_folder_slots(session, mode=mode, duration_sec=60.0) == [
            "layer_1"
        ]


def test_repopulate_leaves_a_locked_layers_list(tmp_path: Path) -> None:
    session = _session(tmp_path, trigger="timer", timeline_enabled=True)
    layer = session.layers["layer_1"]
    (layer.playlist.current_dir / "b.milk").write_text("MILK")
    kept = [PresetListEntry("a.milk")]
    layer.preset_list = list(kept)
    layer.locked = True
    with _fake_copy():
        repopulate_preset_lists(
            session,
            mode="directory random",
            project_dir=tmp_path,
            duration_sec=60.0,
        )
    assert layer.preset_list == kept
    assert repopulate_folder_slots(
        session, mode="directory random", duration_sec=60.0
    ) == []


def test_vetted_picks_keep_listed_entries_in_place() -> None:
    a = PresetListEntry("a.milk")
    plan = {"layer_1": [a, Pick(Path("x.milk")), Pick(Path("y.milk"))]}
    out = with_vetted_picks(plan, [None, Path("z.milk")])
    assert out["layer_1"][0] == a
    assert [item.source for item in out["layer_1"][1:]] == [Path("z.milk")]


def _pack(tmp: Path, *names: str) -> tuple[Path, dict[str, Path], PresetLibrary]:
    folder = (tmp / "presets" / "pack").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    files = {name: folder / f"{name}.milk" for name in names}
    for name, path in files.items():
        path.write_text(f"MILK {name}")
    library = PresetLibrary.in_memory()
    library.index(tmp / "presets")
    return folder, files, library


def _defaults(*paths: Path):
    return patch(
        "cleave.default_blacklist.default_blacklist",
        return_value=frozenset(preset_hash(path) for path in paths),
    )


def test_pools_leave_blacklisted_presets_out_of_favourites(tmp_path: Path) -> None:
    folder, files, library = _pack(tmp_path, "good", "bad")
    tag = library.add_tag("tagged")
    for path in files.values():
        library.set_tagged(path, tag, True)
    library.set_blacklisted(files["bad"], True)
    for collection in library.favourite_collections():
        playlist = playlist_at_collection(collection, current_dir=folder, catalog=library)
        assert browse_pool(playlist) == (files["good"],)
        assert generate_pool(playlist) == (files["good"],)


def test_a_layer_browsing_blacklisted_still_gets_those_presets(tmp_path: Path) -> None:
    folder, files, library = _pack(tmp_path, "good", "bad")
    library.set_blacklisted(files["bad"], True)
    with _defaults(files["bad"]):
        for collection in ("blacklisted", "all_blacklisted", "blacklisted_manual"):
            playlist = playlist_at_collection(
                collection, current_dir=folder, catalog=library
            )
            assert generate_pool(playlist) == (files["bad"],)


def test_generate_pool_skips_the_default_blacklist_unless_exempt(tmp_path: Path) -> None:
    folder, files, library = _pack(tmp_path, "good", "shipped", "exempt")
    # Taking a screening mark off exempts the preset from checks.
    library.set_blacklisted(files["exempt"], True, "too_dark")
    library.set_blacklisted(files["exempt"], False)
    playlist = playlist_at_dir(folder, catalog=library)
    with _defaults(files["shipped"], files["exempt"]):
        assert generate_pool(playlist) == (files["exempt"], files["good"])
        assert set(browse_pool(playlist)) == set(files.values())


def test_generate_never_picks_or_swaps_in_a_default_blacklisted_preset(
    tmp_path: Path,
) -> None:
    session = _session(tmp_path)
    folder, files, library = _pack(tmp_path, "a", "b", "shipped")
    layer = session.layers["layer_1"]
    layer.playlist = playlist_at_dir(folder, catalog=library)
    layer.preset_duration = 10.0
    kept = PresetListEntry("/project/presets/a.milk", str(files["a"]))
    with _defaults(files["shipped"]):
        for mode in ("directory random", "directory sequential", "top up"):
            layer.preset_list = [kept] if mode == "top up" else []
            plan = plan_repopulate(session, mode=mode, duration_sec=60.0)
            picks = [item for item in plan["layer_1"] if isinstance(item, Pick)]
            assert picks
            for pick in picks:
                assert files["shipped"] not in (pick.source, *pick.pool)


def test_generate_pool_skips_utility_presets_unless_there_is_nothing_else(
    tmp_path: Path,
) -> None:
    folder, files, library = _pack(tmp_path, "good", "scope")
    tag = library.add_tag("utility")
    library.set_favourite(files["good"], True)
    library.set_tagged(files["scope"], tag, True)

    everything = playlist_at_collection("all_favourites", current_dir=folder, catalog=library)
    assert generate_pool(everything) == (files["good"],)
    assert set(browse_pool(everything)) == set(files.values())
    assert generate_pool(playlist_at_dir(folder, catalog=library)) == (files["good"],)

    tagged = playlist_at_collection(
        library.tag_collections()[0], current_dir=folder, catalog=library
    )
    assert generate_pool(tagged) == (files["scope"],)
