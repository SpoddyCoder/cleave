"""Every navigator row keeps to the navigator row rules in live-tuning-ui.md."""

from __future__ import annotations

import inspect
from operator import attrgetter

import pytest

from cleave.viz import frame_finish
from cleave.viz.navigator import (
    LAYER_PAGES,
    NAV_ROOTS,
    SPECIAL_TOGGLES,
    SWITCHED_CHILD_IDS,
    TEXT_PAGES,
    TOGGLE_ENABLED,
    TOGGLE_LOCK,
    NavPage,
    all_navigator_ids,
    build_navigator,
)
from cleave.viz.row_hotkeys import node_header_descriptor
from tests.support.text_cards import put_text_layers, text_layer
from tests.support.viz import make_controls

_CHILDREN = [(root, page) for root in NAV_ROOTS for page in root.children]
_PAGES = [*NAV_ROOTS, *(page for _root, page in _CHILDREN), *LAYER_PAGES, *TEXT_PAGES]
# Words that stay lower case in a title, and signs.
_SMALL_WORDS = {"/", "and", "of", "the"}


def _session(mode: str = "stack"):
    session = make_controls(("layer_1", "layer_2")).session
    session.layout.mode = mode
    put_text_layers(session, [text_layer()])
    return session


@pytest.mark.parametrize("mode", ["stack", "split"])
def test_controls_run_on_off_then_special_then_lock(mode: str) -> None:
    session = _session(mode)
    order = {TOGGLE_ENABLED: 0, **dict.fromkeys(SPECIAL_TOGGLES, 1), TOGGLE_LOCK: 2}
    for node in build_navigator(session, all_navigator_ids(session)):
        columns = [order[toggle.id] for toggle in node.toggles if toggle.id in order]
        # Strictly rising, so no column holds two controls.
        assert columns == sorted(set(columns)), node.id


@pytest.mark.parametrize(("root", "page"), _CHILDREN, ids=lambda page: page.id)
def test_the_lock_is_on_the_root_only(root: NavPage, page: NavPage) -> None:
    assert page.lock is None
    assert root.lock is not None


@pytest.mark.parametrize(
    "root", [root for root in NAV_ROOTS if root.lock is not None], ids=lambda r: r.id
)
def test_a_locked_root_refuses_its_own_and_its_childrens_switches(root: NavPage) -> None:
    session = _session()
    owner, _, name = root.lock.rpartition(".")
    setattr(attrgetter(owner)(session) if owner else session, name, True)
    for node in build_navigator(session, {root.id}):
        if root.id in (node.id, node.parent_id):
            assert all(t.blocked for t in node.toggles if t.id == TOGGLE_ENABLED)


def test_every_switch_names_an_on_off_value_and_a_header() -> None:
    session = _session()
    for page in _PAGES:
        if page.switch is not None:
            assert isinstance(attrgetter(page.switch)(session), bool), page.id
    for page_id in SWITCHED_CHILD_IDS:
        assert node_header_descriptor(page_id) is not None


@pytest.mark.parametrize(("root", "page"), _CHILDREN, ids=lambda page: page.id)
def test_a_closed_root_tells_a_childs_switch(root: NavPage, page: NavPage) -> None:
    if page.switch is None:
        return
    session = _session()
    owner, _, name = page.switch.rpartition(".")
    labels = []
    for on in (True, False):
        setattr(attrgetter(owner)(session), name, on)
        nodes = {node.id: node for node in build_navigator(session, ())}
        labels.append(nodes[root.id].label_value)
    assert labels[0] != labels[1]


def test_post_fx_lists_its_effects_in_the_order_they_run() -> None:
    source = inspect.getsource(frame_finish.finish_content_frame)
    calls = {
        "post_fx.mirror": "apply_post_fx_mirror(",
        "post_fx.bloom": "apply_post_fx_bloom(",
        "post_fx.colour": "apply_post_fx_colour(",
        "post_fx.fade": "apply_frame_fade(",
    }
    (post_fx,) = [root for root in NAV_ROOTS if root.id == "post_fx"]
    pages = [page.id for page in post_fx.children]
    assert pages == sorted(calls, key=lambda page_id: source.index(calls[page_id]))


@pytest.mark.parametrize("page", _PAGES, ids=lambda page: page.id)
def test_names_are_title_case_and_a_tab_is_a_word_of_the_name(page: NavPage) -> None:
    words = page.label.split()
    assert all(word[0].isupper() for word in words if word not in _SMALL_WORDS)
    if page.tab:
        assert page.tab in words and page.tab != page.label


@pytest.mark.parametrize(("root", "page"), _CHILDREN, ids=lambda page: page.id)
def test_a_child_does_not_repeat_its_parents_name(root: NavPage, page: NavPage) -> None:
    assert root.label.lower() not in page.label.lower()
