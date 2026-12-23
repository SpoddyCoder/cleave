"""Saved preset lists: shared by content, never by object."""

from __future__ import annotations

from pathlib import Path

import yaml

from cleave.config_schema.layers import persist_preset_list
from cleave.preset_list_entry import PresetListEntry


def test_two_layers_with_the_same_list_save_without_yaml_aliases(tmp_path: Path) -> None:
    entries = [PresetListEntry(path=str(tmp_path / "presets" / "a.milk"))]
    first = persist_preset_list(entries, tmp_path)
    second = persist_preset_list(list(entries), tmp_path)
    assert first == second == [{"path": "presets/a.milk"}]
    text = yaml.safe_dump({"layer_1": first, "layer_2": second})
    assert "&" not in text and "*" not in text


def test_an_edited_list_saves_its_new_content(tmp_path: Path) -> None:
    entries = [PresetListEntry(path=str(tmp_path / "a.milk"))]
    persist_preset_list(entries, tmp_path)
    entries.append(PresetListEntry(path=str(tmp_path / "b.milk"), source="/x/b.milk"))
    assert persist_preset_list(entries, tmp_path) == [
        {"path": "a.milk"},
        {"path": "b.milk", "source": "/x/b.milk"},
    ]
