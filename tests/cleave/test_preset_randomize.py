"""Randomize presets: folder and favourite pools, and dealing without repeats."""

from __future__ import annotations

import random
from pathlib import Path

from cleave.preset_library import FavouriteTag
from cleave.preset_randomize import (
    LayerRequest,
    PresetSource,
    favourite_sources,
    library_preset_folders,
    plan_randomize,
    preset_folders,
)

ROOT = Path("/presets")


def _folder(name: str, count: int) -> tuple[Path, tuple[Path, ...]]:
    folder = ROOT / name
    return folder, tuple(folder / f"{name}_{i}.milk" for i in range(count))


def _request(
    slot: str,
    count: int,
    current: tuple[Path, tuple[Path, ...]],
    *,
    repeat: bool = False,
    avoid: Path | None = None,
) -> LayerRequest:
    folder, presets = current
    return LayerRequest(slot, count, PresetSource(presets, folder=folder), repeat=repeat, avoid=avoid)


class _Catalog:
    def __init__(self, paths: tuple[Path, ...], *, blacklist=(), favourites=None) -> None:
        self._paths = paths
        self._blacklist = set(blacklist)
        self._favourites = favourites or {}

    def indexed_paths(self) -> tuple[Path, ...]:
        return self._paths

    def visible(self, paths):
        return tuple(p for p in paths if p not in self._blacklist)

    def favourite_collections(self):
        return tuple(self._favourites)

    def collection_paths(self, collection):
        return self._favourites.get(collection, ())


def test_preset_folders_groups_presets_by_the_folder_holding_them() -> None:
    a = ROOT / "a" / "x.milk"
    b = ROOT / "a" / "sub" / "y.milk"
    assert preset_folders([b, a]) == {ROOT / "a": (a,), ROOT / "a" / "sub": (b,)}


def test_library_folders_leave_blacklisted_presets_out() -> None:
    a = ROOT / "a" / "x.milk"
    b = ROOT / "b" / "y.milk"
    catalog = _Catalog((a, b), blacklist=(b,))
    assert library_preset_folders(catalog, ROOT) == {ROOT / "a": (a,)}


def test_library_folders_walk_the_disk_without_an_index(tmp_path: Path) -> None:
    (tmp_path / "pack" / "sub").mkdir(parents=True)
    (tmp_path / "pack" / "sub" / "one.milk").write_text("x")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "two.milk").write_text("x")
    folders = library_preset_folders(_Catalog(()), tmp_path)
    assert list(folders) == [tmp_path / "pack" / "sub"]


def test_favourite_sources_skip_empty_collections() -> None:
    fav = ROOT / "a" / "x.milk"
    catalog = _Catalog(
        (),
        favourites={"all_favourites": (fav,), FavouriteTag("empty"): ()},
    )
    assert favourite_sources(catalog) == (PresetSource((fav,), collection="all_favourites"),)


def test_favourite_sources_leave_out_small_tags_only_when_asked() -> None:
    few = tuple(ROOT / "a" / f"{n}.milk" for n in range(2))
    many = tuple(ROOT / "b" / f"{n}.milk" for n in range(3))
    catalog = _Catalog(
        (),
        favourites={
            "all_favourites": few,
            FavouriteTag("few"): few,
            FavouriteTag("many"): many,
        },
    )
    assert len(favourite_sources(catalog)) == 3
    assert [s.collection for s in favourite_sources(catalog, min_tag_presets=3)] == [
        "all_favourites",
        FavouriteTag("many"),
    ]


def test_both_gives_each_layer_a_new_folder_that_holds_enough_presets() -> None:
    small, big, current = _folder("small", 2), _folder("big", 10), _folder("current", 10)
    folders = dict([small, big, current])
    plans = plan_randomize(
        [_request("layer_1", 5, current)],
        what="both",
        source="library",
        same_directory=False,
        folders=folders,
        rng=random.Random(1),
    )
    assert plans[0].source is not None
    assert plans[0].source.folder == big[0]
    assert len(plans[0].presets) == 5
    assert set(plans[0].presets) <= set(big[1])


def test_layers_do_not_share_presets_while_the_folder_has_others() -> None:
    shared = _folder("shared", 6)
    plans = plan_randomize(
        [_request("layer_1", 3, shared), _request("layer_2", 3, shared)],
        what="presets",
        source="library",
        same_directory=False,
        folders={},
        rng=random.Random(2),
    )
    assert plans[0].source is None
    assert not set(plans[0].presets) & set(plans[1].presets)
    assert len(set(plans[0].presets) | set(plans[1].presets)) == 6


def test_a_short_pool_repeats_only_for_a_layer_that_cycles() -> None:
    pool = _folder("pool", 3)
    capped, cycled = plan_randomize(
        [_request("layer_1", 5, pool), _request("layer_2", 5, pool, repeat=True)],
        what="presets",
        source="library",
        same_directory=False,
        folders={},
        rng=random.Random(3),
    )
    assert len(capped.presets) == 3
    assert len(cycled.presets) == 5


def test_a_single_pick_steps_away_from_the_preset_showing_now() -> None:
    pool = _folder("pool", 2)
    for seed in range(10):
        (plan,) = plan_randomize(
            [_request("layer_1", 1, pool, avoid=pool[1][0])],
            what="presets",
            source="library",
            same_directory=False,
            folders={},
            rng=random.Random(seed),
        )
        assert plan.presets == (pool[1][1],)


def test_directory_only_keeps_the_presets() -> None:
    current, other = _folder("current", 4), _folder("other", 4)
    (plan,) = plan_randomize(
        [_request("layer_1", 4, current)],
        what="directory",
        source="library",
        same_directory=False,
        folders=dict([current, other]),
        rng=random.Random(4),
    )
    assert plan.source is not None and plan.source.folder == other[0]
    assert plan.presets == ()


def test_inside_picks_a_folder_below_the_layers_own() -> None:
    parent = _folder("pack", 4)
    child = (ROOT / "pack" / "deep", (ROOT / "pack" / "deep" / "d.milk",))
    elsewhere = _folder("elsewhere", 9)
    (plan,) = plan_randomize(
        [_request("layer_1", 1, parent)],
        what="both",
        source="inside",
        same_directory=False,
        folders=dict([parent, child, elsewhere]),
        rng=random.Random(5),
    )
    assert plan.source is not None and plan.source.folder == child[0]


def test_inside_keeps_the_folder_when_nothing_is_below() -> None:
    leaf = _folder("leaf", 4)
    (plan,) = plan_randomize(
        [_request("layer_1", 2, leaf)],
        what="both",
        source="inside",
        same_directory=False,
        folders=dict([leaf, _folder("other", 4)]),
        rng=random.Random(6),
    )
    assert plan.source is None
    assert set(plan.presets) <= set(leaf[1])


def test_within_picks_the_layers_folder_or_one_below() -> None:
    parent = _folder("pack", 4)
    child = (ROOT / "pack" / "deep", (ROOT / "pack" / "deep" / "d.milk",))
    elsewhere = _folder("elsewhere", 9)
    picked = {
        plan_randomize(
            [_request("layer_1", 1, parent)],
            what="directory",
            source="within",
            same_directory=False,
            folders=dict([parent, child, elsewhere]),
            rng=random.Random(seed),
        )[0].source.folder
        for seed in range(30)
    }
    assert picked == {parent[0], child[0]}


def test_within_picks_below_a_folder_with_no_presets_of_its_own() -> None:
    child = (ROOT / "pack" / "deep", (ROOT / "pack" / "deep" / "d.milk",))
    empty = PresetSource((), folder=ROOT / "pack")
    (plan,) = plan_randomize(
        [LayerRequest("layer_1", 1, empty)],
        what="directory",
        source="within",
        same_directory=False,
        folders=dict([child, _folder("elsewhere", 4)]),
        rng=random.Random(8),
    )
    assert plan.source is not None and plan.source.folder == child[0]


def test_same_directory_gives_every_layer_one_folder() -> None:
    folders = dict(_folder(f"f{i}", 8) for i in range(6))
    current = _folder("f0", 8)
    plans = plan_randomize(
        [_request(f"layer_{i}", 2, current) for i in range(4)],
        what="both",
        source="library",
        same_directory=True,
        folders=folders,
        rng=random.Random(7),
    )
    assert len({plan.source for plan in plans}) == 1
    dealt = [p for plan in plans for p in plan.presets]
    assert len(dealt) == len(set(dealt)) == 8


def test_favourites_pick_a_collection() -> None:
    tagged = PresetSource((ROOT / "a" / "x.milk",), collection=FavouriteTag("warm"))
    (plan,) = plan_randomize(
        [_request("layer_1", 1, _folder("a", 3))],
        what="both",
        source="favourites",
        same_directory=False,
        folders={},
        favourites=(tagged,),
        rng=random.Random(8),
    )
    assert plan.source == tagged
    assert plan.presets == tagged.presets


def test_without_prefer_roomy_a_small_folder_is_picked_too() -> None:
    current, small, big = _folder("current", 4), _folder("small", 1), _folder("big", 8)
    picked = set()
    for seed in range(30):
        (plan,) = plan_randomize(
            [_request("layer_1", 8, current)],
            what="directory",
            source="library",
            same_directory=False,
            folders=dict([current, small, big]),
            rng=random.Random(seed),
            prefer_roomy=False,
        )
        assert plan.source is not None
        picked.add(plan.source.folder)
    assert picked == {small[0], big[0]}
