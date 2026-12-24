"""Every inspector page keeps to the page layout rules in live-tuning-ui.md."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from cleave.viz import inspector
from cleave.viz.config_pages import CONFIG_PAGES
from cleave.viz.navigator import _LAYER_PAGES, _STATIC_CHILDREN, _TOP_LEVEL
from cleave.viz.row_kinds import RowKind
from cleave.viz.row_sections import (
    CURATION_LAYER_SECTION,
    SECTION_SWITCH_KINDS,
    TIMELINE_CLIP_GROUP,
    TIMELINE_CLIP_SELECTED,
    TRACK_SECTION,
    SectionDef,
    SectionNode,
)
from cleave.viz.row_spec import row_spec

_PAGES: dict[str, SectionDef] = {
    **inspector._PAGE_SECTIONS,
    **inspector._LAYER_PAGE_SECTIONS,
    "layer": TRACK_SECTION,
    "layer (curation)": CURATION_LAYER_SECTION,
    # One clip selected, or several: the strip row page shows one or the other.
    "clip": SectionDef(
        header_kind=None, context="per_slot", children=TIMELINE_CLIP_SELECTED.children
    ),
    "clips": SectionDef(
        header_kind=None, context="per_slot", children=TIMELINE_CLIP_GROUP.children
    ),
}

# Pages not yet converted. Take a page off when it is; never add one.
_PENDING_PAGES = frozenset(
    {
        "settings.general",
        "settings.ui",
        "settings.latency",
        "settings.dev_tools",
        "layer (curation)",
        "milkdrop_preset",
    }
)

# Pages that are one list or a stack of cards, with no groups to head.
_LIST_PAGES = frozenset(
    {"layout.mixer", "timeline.song_markers", "preset_list", "effects"}
)

# Headings that repeat their page's name, each with its reason in the rules.
_NAMED_AS_PAGE = frozenset({RowKind.POST_FX_COLOUR_COLOUR_HEADER})

_PAGE_NAMES: dict[str, str] = {
    **{node.id: node.label for node in _TOP_LEVEL},
    **{page: name for pages in _STATIC_CHILDREN.values() for page, name in pages},
    **{page.id: page.label for page in CONFIG_PAGES},
    **dict(_LAYER_PAGES),
}


def _flat(nodes: tuple[SectionNode, ...]) -> Iterator[SectionNode]:
    """*nodes* with each conditional group's rows in its place."""
    for node in nodes:
        if node.conditional is not None:
            yield from _flat(node.conditional.children)
        else:
            yield node


def _leaves(section: SectionDef) -> list[RowKind]:
    return [n.leaf_kind for n in _flat(section.children) if n.leaf_kind is not None]


def _groups(section: SectionDef) -> list[SectionDef]:
    return [n.subsection for n in _flat(section.children) if n.subsection is not None]


def _is_switch(kind: RowKind) -> bool:
    return kind in SECTION_SWITCH_KINDS or row_spec(kind).panel_label == "enabled"


def _all_groups() -> list[tuple[str, SectionDef]]:
    return [(page, group) for page, section in _PAGES.items() for group in _groups(section)]


def _group_id(value: object) -> str:
    return value.header_kind.name if isinstance(value, SectionDef) else str(value)


_EACH_GROUP = pytest.mark.parametrize(("page", "group"), _all_groups(), ids=_group_id)


@pytest.mark.parametrize("page", sorted(_PAGES.keys() - _LIST_PAGES))
def test_every_setting_sits_under_a_heading(page: str) -> None:
    unheaded = _leaves(_PAGES[page])
    if page in _PENDING_PAGES:
        assert unheaded, f"{page} is converted: take it off _PENDING_PAGES"
        return
    assert unheaded == []


@pytest.mark.parametrize("page", sorted(_PAGES))
def test_general_group_comes_first(page: str) -> None:
    headers = [group.header_kind for group in _groups(_PAGES[page])]
    assert RowKind.PAGE_GENERAL_HEADER not in headers[1:]


@pytest.mark.parametrize("page", sorted(_PAGES.keys() - _PENDING_PAGES))
def test_page_switches_sit_in_the_general_group(page: str) -> None:
    for group in _groups(_PAGES[page]):
        if group.header_kind is not RowKind.PAGE_GENERAL_HEADER:
            assert not SECTION_SWITCH_KINDS & set(_leaves(group))


@_EACH_GROUP
def test_switches_come_first_in_their_group(page: str, group: SectionDef) -> None:
    switches = [_is_switch(kind) for kind in _leaves(group)]
    assert switches == sorted(switches, reverse=True)


@_EACH_GROUP
def test_only_general_may_hold_one_row(page: str, group: SectionDef) -> None:
    if group.header_kind is not RowKind.PAGE_GENERAL_HEADER:
        assert len(_leaves(group)) >= 2


@_EACH_GROUP
def test_heading_is_sentence_case_with_help(page: str, group: SectionDef) -> None:
    spec = row_spec(group.header_kind)
    first, *rest = spec.panel_label.split()
    assert first == first.capitalize()
    assert all(word == word.lower() for word in rest)
    assert spec.help_title
    assert spec.help_description


@_EACH_GROUP
def test_heading_does_not_repeat_the_page_name(page: str, group: SectionDef) -> None:
    if group.header_kind not in _NAMED_AS_PAGE:
        label = row_spec(group.header_kind).panel_label
        assert label.casefold() != _PAGE_NAMES.get(page, "").casefold()
