"""Every inspector page keeps to the page layout rules in live-tuning-ui.md."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from cleave.viz import inspector
from cleave.viz.config_pages import CONFIG_PAGES
from cleave.viz.navigator import LAYER_PAGES, NAV_ROOTS, TEXT_PAGES
from cleave.viz.row_kinds import RowAffordance, RowKind
from cleave.viz.row_sections import (
    CURATION_LAYER_SECTION,
    SECTION_SWITCH_KINDS,
    TEXT_LAYER_SECTION_KINDS,
    TIMELINE_CLIP_GROUP,
    TIMELINE_CLIP_SELECTED,
    TRACK_SECTION,
    SectionDef,
    SectionNode,
    text_clip_section,
    text_layer_section,
)
from cleave.viz.row_spec import row_spec

_PAGES: dict[str, SectionDef] = {
    **inspector._PAGE_SECTIONS,
    **inspector._LAYER_PAGE_SECTIONS,
    "layer": TRACK_SECTION,
    "text layer": text_layer_section("text_layer:text_1"),
    "text clip": text_clip_section("text_layer:text_1"),
    **{
        f"{of} {page}": build("text_layer:text_1", has_clips=True)
        for page, build in inspector._TEXT_PAGE_SECTIONS.items()
        for of in ("text layer", "text clip")
    },
    "layer (curation)": CURATION_LAYER_SECTION,
    # One clip selected, or several: the strip row page shows one or the other.
    "clip": SectionDef(
        header_kind=None, context="per_slot", children=TIMELINE_CLIP_SELECTED.children
    ),
    "clips": SectionDef(
        header_kind=None, context="per_slot", children=TIMELINE_CLIP_GROUP.children
    ),
}

# Pages that are one list or a stack of cards, with no groups to head.
_LIST_PAGES = frozenset(
    {"layers", "mixer", "timeline.song_markers"}
)

# Headings that repeat their page's name, each with its reason in the rules.
_NAMED_AS_PAGE = frozenset(
    {
        RowKind.POST_FX_COLOUR_COLOUR_HEADER,
        RowKind.TRACK_PLACEMENT_BOX_HEADER,
        RowKind.TEXT_LAYER_PLACEMENT_BOX_HEADER,
    }
)

_PAGE_NAMES: dict[str, str] = {
    **{page.id: page.label for root in NAV_ROOTS for page in (root, *root.children)},
    **{page.id: page.label for page in CONFIG_PAGES},
    **{page.id: page.label for page in LAYER_PAGES},
    **{
        f"{of} {page.id}": page.label
        for page in TEXT_PAGES
        for of in ("text layer", "text clip")
    },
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
    # A clip's page says why it has no settings while several are selected, and
    # Visualizer Cuts and Washout Guards while every visualizer is in the split screen.
    assert set(_leaves(_PAGES[page])) <= {
        RowKind.TEXT_CLIP_SEVERAL_NOTE,
        RowKind.TIMELINE_CUTS_NOTICE,
        RowKind.WASHOUT_GUARDS_NOTICE,
    }
    assert _PAGES[page].append_dynamic_children is None


@pytest.mark.parametrize("page", sorted(_PAGES))
def test_general_group_comes_first(page: str) -> None:
    headers = [group.header_kind for group in _groups(_PAGES[page])]
    assert RowKind.PAGE_GENERAL_HEADER not in headers[1:]


@pytest.mark.parametrize("page", sorted(_PAGES))
def test_page_switches_sit_in_the_general_group(page: str) -> None:
    for group in _groups(_PAGES[page]):
        if group.header_kind is not RowKind.PAGE_GENERAL_HEADER:
            assert not SECTION_SWITCH_KINDS & set(_leaves(group))


@_EACH_GROUP
def test_switches_come_first_in_their_group(page: str, group: SectionDef) -> None:
    switches = [_is_switch(kind) for kind in _leaves(group)]
    assert switches == sorted(switches, reverse=True)


# Totals with a single count under them, not settings.
_ONE_COUNT_GROUPS = frozenset({RowKind.PRESETS_LIBRARY_PRESETS_HEADER})


@_EACH_GROUP
def test_only_general_may_hold_one_row(page: str, group: SectionDef) -> None:
    if group.append_dynamic_children is not None:
        return
    # A heading over a button alone, holds no settings.
    if not _leaves(group) and any(node.commands for node in group.children):
        return
    if group.header_kind not in {
        RowKind.PAGE_GENERAL_HEADER,
        *_ONE_COUNT_GROUPS,
    }:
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


def test_each_text_setting_is_on_the_layers_pages_or_its_clips() -> None:
    assert inspector._TEXT_PAGE_SECTIONS.keys() == {page.id for page in TEXT_PAGES}

    def rows_of(prefix: str) -> list[RowKind]:
        return [
            kind
            for name, page in _PAGES.items()
            if name.startswith(prefix)
            for group in _groups(page)
            for kind in _leaves(group)
        ]

    layer, clip = rows_of("text layer"), rows_of("text clip")
    # Which clips it changes is in the title of every one of them.
    assert all(page.clip_buttons == name.startswith("text ") for name, page in _PAGES.items())
    for settings in (layer, clip):
        # Align is under Title only while there is no Body group to hold it.
        assert settings.count(RowKind.TEXT_LAYER_ALIGN) == 2
        assert len(settings) == len(set(settings)) + 1
    # Both have the whole look; only a clip has words and times.
    words = {
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_CLIP_BODY,
        RowKind.TEXT_CLIP_START,
        RowKind.TEXT_CLIP_END,
    }
    own = set(_leaves(_groups(_PAGES["text layer"])[0]))
    assert set(layer) - own == set(clip) - words
    headers_and_buttons = {
        kind
        for kind in TEXT_LAYER_SECTION_KINDS
        if row_spec(kind).affordance in (RowAffordance.HEADING, RowAffordance.COMMAND)
    }
    # Made for each clip: the list on the layer's page, and the buttons. And
    # the line in place of a clip's settings.
    listed = {
        RowKind.TEXT_LAYER_CLIP,
        RowKind.TEXT_CLIP_PICK,
        RowKind.TEXT_CLIP_PICK_ALL,
        RowKind.TEXT_CLIP_SEVERAL_NOTE,
    }
    assert {*layer, *clip} == TEXT_LAYER_SECTION_KINDS - headers_and_buttons - listed
