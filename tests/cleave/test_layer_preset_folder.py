"""A layer's folder or favourite tag is saved with the project and comes back."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from cleave.config import load_config
from cleave.config_schema.persist import persisted_session_payload
from cleave.preset_library import FavouriteTag, PresetCollection, PresetLibrary
from cleave.preset_playlist import scan_all_layers
from cleave.viz.layer_mutations import move_layer_browse
from cleave.viz.layer_problems import PRESET_TAG_MISSING, layer_notices, layer_problems
from tests.support.config import saved_layer
from cleave.viz.session import TuningSession, session_from_cfg

SLOT = "layer_1"
TAG = FavouriteTag("novelty")


class _Project:
    """Presets pack/{a,b}.milk and other/c.milk; c is tagged novelty."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "presets"
        self.config = tmp_path / "project" / "cleave.yaml"
        self.config.parent.mkdir()
        self.a, self.b = self.add("pack/a.milk"), self.add("pack/b.milk")
        self.c = self.add("other/c.milk")
        self.library = PresetLibrary.in_memory()
        self.library.index(self.root)
        self.library.add_tag("novelty")
        self.library.set_tagged(self.c, "novelty", True)
        self.write({"stem": "drums", "preset": "pack/a.milk"})

    def add(self, name: str, content: str | None = None) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content or name, encoding="utf-8")
        return path.resolve()

    def write(self, layer: dict) -> None:
        layer = {**layer, "id": SLOT, "type": "visualizer"}
        self.config.write_text(
            yaml.safe_dump(
                {"paths": {"preset_root": str(self.root)}, "layers": [layer]}
            ),
            encoding="utf-8",
        )

    def open(self) -> TuningSession:
        self.cfg = load_config(self.config, self.config.parent)
        session = session_from_cfg(
            self.cfg, scan_all_layers(self.cfg, catalog=self.library)
        )
        session.preset_health.check_on_disk(session)
        return session

    def saved(self, session: TuningSession) -> dict:
        return saved_layer(persisted_session_payload(self.cfg, session), SLOT)

    def reopen(self, session: TuningSession) -> TuningSession:
        layer = self.saved(session)
        self.write(layer)
        fresh = self.open()
        # Opening a project never marks it as changed.
        assert self.saved(fresh) == layer
        return fresh

    def browse(
        self, session: TuningSession, target: Path | PresetCollection
    ) -> None:
        folder = target if isinstance(target, Path) else None
        move_layer_browse(
            session, self.root, SLOT, folder=folder,
            collection=None if folder is not None else target,
        )


@pytest.fixture
def project(tmp_path: Path) -> _Project:
    return _Project(tmp_path)


def test_a_layer_in_its_presets_folder_saves_no_folder(project: _Project) -> None:
    session = project.open()
    assert "preset_folder" not in project.saved(session)
    assert project.reopen(session).layers[SLOT].playlist.collection is None


@pytest.mark.parametrize(
    ("target", "saved"),
    [(TAG, {"tag": "novelty"}), ("all_favourites", {"collection": "all_favourites"})],
)
def test_a_tag_comes_back(
    project: _Project, target: PresetCollection, saved: dict[str, str]
) -> None:
    session = project.open()
    project.browse(session, target)
    assert project.saved(session)["preset_folder"] == saved
    playlist = project.reopen(session).layers[SLOT].playlist
    assert playlist.collection == target
    assert playlist.current == project.c
    assert playlist.paths == (project.c,)


def test_the_saved_preset_stays_after_leaving_the_tag(project: _Project) -> None:
    session = project.open()
    project.browse(session, TAG)
    project.library.set_tagged(project.c, "novelty", False)
    playlist = project.reopen(session).layers[SLOT].playlist
    assert (playlist.collection, playlist.current) == (TAG, project.c)


def test_another_copy_of_the_preset_is_listed_once(project: _Project) -> None:
    copy = project.add("zz/copy.milk", "other/c.milk")
    project.library.index(project.root)
    project.write(
        {"stem": "drums", "preset": "zz/copy.milk", "preset_folder": {"tag": "novelty"}}
    )
    playlist = project.open().layers[SLOT].playlist
    assert playlist.paths == (copy,)
    playlist.refresh_collection()
    assert playlist.paths == (copy,)


def test_a_missing_tag_is_kept_and_flagged_but_plays(project: _Project) -> None:
    session = project.open()
    project.browse(session, TAG)
    project.library.delete_tag("novelty")
    fresh = project.reopen(session)
    playlist = fresh.layers[SLOT].playlist
    assert (playlist.collection, playlist.current) == (TAG, project.c)
    assert fresh.preset_health.browse_problem(playlist) == PRESET_TAG_MISSING
    assert [n.message for n in layer_notices(fresh, SLOT)] == [
        "Favourite tag not found: novelty"
    ]
    assert layer_problems(fresh, SLOT) == ()


def test_a_tag_matches_ignoring_case(project: _Project) -> None:
    project.write(
        {"stem": "drums", "preset": "other/c.milk", "preset_folder": {"tag": "Novelty"}}
    )
    session = project.open()
    assert session.layers[SLOT].playlist.collection == TAG
    assert layer_notices(session, SLOT) == ()


def test_a_switching_layer_keeps_its_preset_and_its_folder(project: _Project) -> None:
    session = project.open()
    layer = session.layers[SLOT]
    layer.preset_switching, layer.preset_switching_trigger = "on", "timer"
    for target in (project.c.parent, TAG):
        project.browse(session, target)
        saved = project.saved(session)
        assert saved["preset"] == "pack/a.milk"
        fresh = project.reopen(session).layers[SLOT]
        assert fresh.home_folder() == target
        assert fresh.layer_preset == fresh.playlist.current == project.a
    project.browse(session, project.a.parent)
    assert "preset_folder" not in project.saved(session)


def test_a_preview_does_not_change_the_saved_folder(project: _Project) -> None:
    session = project.open()
    layer = session.layers[SLOT]
    layer.preset_switching, layer.preset_switching_trigger = "on", "timer"
    project.browse(session, TAG)
    before = project.saved(session)
    layer.resume_browse, layer.switching_paused = layer.browse_snapshot(), True
    project.browse(session, project.a.parent)
    assert project.saved(session) == before


def test_render_without_a_library_plays_the_saved_preset(project: _Project) -> None:
    session = project.open()
    project.browse(session, TAG)
    project.write(project.saved(session))
    cfg = load_config(project.config, project.config.parent)
    assert scan_all_layers(cfg)[SLOT].current == project.c


@pytest.mark.parametrize("bad", [7, {"tag": ""}, {"collection": "nope"}, {}])
def test_a_bad_folder_is_refused(project: _Project, bad: object) -> None:
    project.write({"stem": "drums", "preset": "pack/a.milk", "preset_folder": bad})
    with pytest.raises(ValueError, match="preset_folder"):
        project.open()
