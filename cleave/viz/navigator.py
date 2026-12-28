"""Navigator tree for the shell.

Nodes are data only. This module does not draw or read keyboard state.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, replace
from operator import attrgetter
from typing import TYPE_CHECKING

from cleave.config_schema.render.overlays import OVERLAY_CARD_NAMES
from cleave.effects.registry import effect_roster
from cleave.stems import stem_overlay_header
from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.viz.config_pages import is_config_page
from cleave.viz.editor_mode_controls import curation_focus_slot, is_preset_curation_mode
from cleave.viz.layer_problems import (
    LayerNotice,
    LayerProblem,
    ProblemPage,
    layer_issues,
    layer_issues_tooltip,
)
from cleave.viz.overlay_items import (
    text_layer_id_of,
    text_layer_key,
    text_layer_label,
)
from cleave.viz.row_kinds import RowDescriptor
from cleave.viz.theme import palette

if TYPE_CHECKING:
    from cleave.viz.layer_visibility import VisibilityOwner
    from cleave.viz.session import TuningSession


LAYER_ID_PREFIX = "layer:"
OVERLAY_ID_PREFIX = "overlay."
# Inspector page of one timeline strip row. It has no navigator row.
TIMELINE_ROW_ID_PREFIX = "timeline.row:"
DEFAULT_SELECTED_ID = "layers"
# The page and row that hold the text layers, as "layers" holds the layers.
TEXT_LAYERS_ID = "overlay.text_layers"
DEFAULT_EXPANDED_IDS = frozenset({"layers"})
# The ImGui atlas must include these; the default Latin range draws them as "?".
TWISTY_EXPANDED = "▾"
TWISTY_COLLAPSED = "▸"

TOGGLE_ENABLED = "enabled"
TOGGLE_SOLO = "solo"
TOGGLE_PREVIEW = "preview"
TOGGLE_LOCK = "lock"
TOGGLE_ADD = "add"
TOGGLE_HOLD = "hold"
TOGGLE_WARN = "warn"
TOGGLE_NOTICE = "notice"
TOGGLE_PLACED = "placed"
# Icons that tell you something about a layer, left of its controls and drawn
# with no box. A press opens or ends what they report.
INFO_TOGGLES = frozenset({TOGGLE_WARN, TOGGLE_NOTICE, TOGGLE_HOLD, TOGGLE_PLACED})
# Layout's stack / split switch: active while split, so the icon shows the mode.
TOGGLE_LAYOUT_MODE = "layout_mode"

# Controls that share the column between on/off and lock: the one control
# special to a row, so a row has at most one of them.
SPECIAL_TOGGLES = (TOGGLE_SOLO, TOGGLE_PREVIEW, TOGGLE_LAYOUT_MODE, TOGGLE_ADD)

LAYER_PAGE_MILKDROP_PRESET = "milkdrop_preset"
LAYER_PAGE_PRESET_LIST = "preset_list"
LAYER_PAGE_EFFECTS = "effects"
LAYER_PAGE_PLACEMENT = "placement"


@dataclass(frozen=True)
class NavPage:
    """What one navigator page is called and which controls its row carries.

    The rules these follow are under Navigator rows in live-tuning-ui.md.
    ``tab`` is the page's name on the inspector's tabs where the label is too
    long. ``switch`` is the session path of the on/off value for a page that
    can be bypassed. ``special`` is the control in the middle column.
    ``block``, on a root, is the session attribute whose ``locked`` covers the
    root and its children; only the root's row carries the lock. ``mode`` is
    the one Layout mode that lists the page. ``parent`` is the layer page a
    layer page sits under, or None for the layer itself.
    """

    id: str
    label: str
    tab: str = ""
    switch: str | None = None
    special: str | None = None
    block: str | None = None
    mode: str | None = None
    parent: str | None = None
    children: tuple[NavPage, ...] = ()

    @property
    def tab_label(self) -> str:
        return self.tab or self.label


# In the order the frame is built. Post-FX children are in the order the
# passes run (``frame_finish.finish_content_frame``).
NAV_ROOTS: tuple[NavPage, ...] = (
    NavPage(
        "layout",
        "Layout",
        special=TOGGLE_LAYOUT_MODE,
        block="layout",
        children=(
            NavPage("layout.mixer", "Mixer"),
            NavPage(
                "layout.washout_guards",
                "Washout Guards",
                tab="Guards",
                switch="layout.washout_guards",
                mode="stack",
            ),
            NavPage("layout.regions", "Regions", mode="split"),
        ),
    ),
    NavPage("layers", "Layers", special=TOGGLE_ADD),
    NavPage(
        "timeline",
        "Timeline",
        switch="timeline.enabled",
        block="timeline",
        children=(
            NavPage("timeline.grid", "Beat / Bar Grid", tab="Grid"),
            NavPage("timeline.clip_cuts", "Clip Cuts", tab="Cuts"),
            NavPage("timeline.song_markers", "Song Markers", tab="Markers"),
        ),
    ),
    NavPage(
        "post_fx",
        "Post-FX",
        block="post_fx",
        children=(
            NavPage("post_fx.mirror", "Mirror", switch="post_fx.mirror.enabled"),
            NavPage("post_fx.bloom", "Bloom", switch="post_fx.bloom.enabled"),
            NavPage("post_fx.colour", "Colour", switch="post_fx.colour.enabled"),
            NavPage("post_fx.fade", "Fade", switch="post_fx.fade.enabled"),
        ),
    ),
    NavPage(
        "overlay",
        "Overlay",
        special=TOGGLE_PREVIEW,
        block="overlays",
        children=(
            NavPage(
                "overlay.opening_card",
                "Opening Card",
                tab="Opening",
                switch="overlays.opening_card.enabled",
            ),
            NavPage(
                "overlay.closing_card",
                "Closing Card",
                tab="Closing",
                switch="overlays.closing_card.enabled",
            ),
            NavPage("overlay.text_layers", "Text Layers", tab="Text", special=TOGGLE_ADD),
        ),
    ),
)

# Pages under each layer. The layer's own row carries their controls.
LAYER_PAGES: tuple[NavPage, ...] = (
    NavPage(LAYER_PAGE_MILKDROP_PRESET, "Milkdrop Preset", tab="Preset"),
    NavPage(
        LAYER_PAGE_PRESET_LIST,
        "Preset List",
        tab="List",
        parent=LAYER_PAGE_MILKDROP_PRESET,
    ),
    NavPage(LAYER_PAGE_EFFECTS, "Effects"),
    NavPage(LAYER_PAGE_PLACEMENT, "Placement"),
)

_ROOTS_BY_ID = {root.id: root for root in NAV_ROOTS}
_LAYER_PAGES_BY_ID = {page.id: page for page in LAYER_PAGES}

# Child pages with their own on/off switch. Their lock stays the root's.
SWITCHED_CHILD_IDS = frozenset(
    page.id for root in NAV_ROOTS for page in root.children if page.switch is not None
)


@dataclass(frozen=True)
class NavToggle:
    """One clickable icon on a navigator row.

    ``id`` is ``TOGGLE_ENABLED``, ``TOGGLE_SOLO``, ``TOGGLE_PREVIEW``,
    ``TOGGLE_LOCK``, ``TOGGLE_ADD``, ``TOGGLE_HOLD``, ``TOGGLE_WARN``,
    ``TOGGLE_NOTICE``, or ``TOGGLE_PLACED``. ``active`` is on, soloed, previewing, or locked. A hold
    toggle is present only while the layer's preset switching is held, a warn
    toggle only while the layer has a problem, and a notice toggle only while
    it has notices and no problem; all are always active, and a warn or
    notice toggle's ``detail`` is its tooltip, naming the one issue or
    saying there are several; a hold toggle's
    names the layer. A placed toggle is present, and active, only on a placed
    layer, with its tooltip in ``detail``. A layer's on/off has a ``detail`` while another layer's
    solo hides it or an override holds it over the timeline. It carries an ``owner`` while the
    timeline or its stem decides when it shows. ``blocked`` is true
    while the section lock refuses the toggle, or Add has no room. ``inert``
    is true while a press is refused for another reason (the timeline owns
    layer visibility): the icon draws as usual and the pointer stays an arrow.
    """

    id: str
    active: bool
    blocked: bool = False
    inert: bool = False
    detail: str = ""
    # A layer's on/off while the timeline or its stem decides when it shows.
    # Drawn through ``live_layer_toggle``, which lights it while the layer
    # shows at the playhead.
    owner: VisibilityOwner | None = None
    # On the closed Layers row, the layer whose icon this is.
    slot: str | None = None


@dataclass(frozen=True)
class NavNode:
    id: str
    label: str
    depth: int
    parent_id: str | None = None
    expandable: bool = False
    # Draws the twisty on the tree line, in place of the row's connector, so
    # the label lines up with siblings that have no twisty. Only for the last
    # child: the line stops above it.
    hang_twisty: bool = False
    slot: str | None = None
    # Drawn after the label in the value colour: Layout's mode, as in "Layout:
    # STACK", and what a closed row hides, as in "Post-FX: 2 on". The label
    # itself stays the page's name.
    label_value: str = ""
    toggles: tuple[NavToggle, ...] = ()
    # What the layers under a closed Layers row would show: a problem or notice
    # and a solo. Not ``toggles``: they act on a layer, not on this page.
    closed_marks: tuple[NavToggle, ...] = ()
    # Leading drag handle that reorders the row; blocked draws it inert.
    draggable: bool = False
    drag_blocked: bool = False
    # Start of the label that belongs to the drag handle: it washes and
    # takes the press with the handle (a layer's number).
    handle_text: str = ""


# The first page tab: the root or layer page the other tabs sit under.
_MAIN_TAB_LABEL = "Main"
# Characters of a text layer's name its tab shows.
_TEXT_TAB_LENGTH = 24

TOP_LEVEL_IDS: tuple[str, ...] = tuple(root.id for root in NAV_ROOTS)

_HIDDEN_IN_CURATION = frozenset({"overlay", "post_fx", "layout", "timeline"})


def layer_node_id(slot: str) -> str:
    """Navigator id for a layer slot."""
    return f"{LAYER_ID_PREFIX}{slot}"


def layer_page_node_id(slot: str, page: str) -> str:
    """Navigator id for one page nested under a layer."""
    return f"{layer_node_id(slot)}:{page}"


def timeline_row_node_id(slot: str) -> str:
    """Inspector page id for the timeline strip row of *slot*."""
    return f"{TIMELINE_ROW_ID_PREFIX}{slot}"


def timeline_row_slot_of(node_id: str) -> str | None:
    """Slot of a timeline row page, or None for any other id."""
    if not node_id.startswith(TIMELINE_ROW_ID_PREFIX):
        return None
    return node_id[len(TIMELINE_ROW_ID_PREFIX) :] or None


def timeline_row_title(session: TuningSession, slot: str) -> str:
    """Breadcrumb for a timeline row page, such as ``Timeline > 1  Drums > Clip``.

    Several selected clips that include one on *slot* read ``... > 4 clips``
    on one layer, or ``Timeline > 6 clips on 3 layers`` across layers.
    """
    if slot not in session.layers:
        return "Timeline"
    selection = session.timeline.clip_selection
    if selection.multiple and selection.on_slot(slot):
        layer_count = len(selection.slots())
        if layer_count > 1:
            return f"Timeline > {selection.count} clips on {layer_count} layers"
    index = session.layer_z_order.index(slot)
    header = stem_overlay_header(session.layers[slot].stem)
    page = f"{selection.count} clips" if selection.multiple and selection.on_slot(slot) else "Clip"
    return f"Timeline > {index + 1}  {header} > {page}"


def layer_slot_of(node_id: str) -> str | None:
    """Slot that owns *node_id*, for a layer or a page nested under one."""
    if not node_id.startswith(LAYER_ID_PREFIX):
        return None
    return node_id[len(LAYER_ID_PREFIX) :].partition(":")[0]


def overlay_node_id(item: str) -> str:
    """Navigator id for a card's or a text layer's page, by overlay item key."""
    return f"{OVERLAY_ID_PREFIX}{item}"


def overlay_item_of(node_id: str) -> str | None:
    """The overlay item key of the card or text layer whose page *node_id* is,
    or None."""
    if not node_id.startswith(OVERLAY_ID_PREFIX):
        return None
    item = node_id[len(OVERLAY_ID_PREFIX) :]
    if item in OVERLAY_CARD_NAMES or text_layer_id_of(item) is not None:
        return item
    return None


def layer_page_of(node_id: str) -> str | None:
    """Layer page name in *node_id*, or None for a layer itself or any other id."""
    if not node_id.startswith(LAYER_ID_PREFIX):
        return None
    return node_id[len(LAYER_ID_PREFIX) :].partition(":")[2] or None


def parent_id_of(node_id: str) -> str | None:
    """Parent navigator id, or None for a root."""
    slot = layer_slot_of(node_id)
    if slot is not None:
        page = layer_page_of(node_id)
        if page is None:
            return "layers"
        parent_page = _LAYER_PAGES_BY_ID[page].parent
        if parent_page is None:
            return layer_node_id(slot)
        return layer_page_node_id(slot, parent_page)
    if _is_text_page(node_id):
        return TEXT_LAYERS_ID
    root, separator, _child = node_id.partition(".")
    return root if separator else None


def root_id(node_id: str) -> str:
    """Top-level id that contains *node_id*."""
    parent = parent_id_of(node_id)
    while parent is not None:
        node_id = parent
        parent = parent_id_of(node_id)
    return node_id


def ancestor_ids(node_id: str) -> set[str]:
    """Ids that must be open for *node_id* to be visible."""
    ancestors: set[str] = set()
    parent = parent_id_of(node_id)
    while parent is not None:
        ancestors.add(parent)
        parent = parent_id_of(parent)
    return ancestors


def visible_top_level_ids(session: TuningSession) -> tuple[str, ...]:
    """Top-level ids ``build_navigator`` may emit, in order."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return tuple(node_id for node_id in TOP_LEVEL_IDS if node_id not in _HIDDEN_IN_CURATION)
    return TOP_LEVEL_IDS


def build_navigator(
    session: TuningSession,
    expanded: Collection[str] | None = None,
    *,
    layer_pages: bool = True,
) -> tuple[NavNode, ...]:
    """Visible navigator rows for *session*.

    *expanded* defaults to ``DEFAULT_EXPANDED_IDS``. A node's children are
    included only while its id is in *expanded*. Preset curation omits every
    root except Layers, and keeps one childless layer for the
    curation focus slot. Without *layer_pages* a layer row never opens.
    """
    if expanded is None:
        expanded = DEFAULT_EXPANDED_IDS
    visible = frozenset(visible_top_level_ids(session))
    nodes: list[NavNode] = []
    for page in NAV_ROOTS:
        if page.id not in visible:
            continue
        root = _root_node(session, page)
        if page.id not in expanded:
            nodes.append(_closed_root(session, root))
            continue
        nodes.append(root)
        if page.id == "layers":
            nodes.extend(_layer_children(session, expanded, layer_pages))
        else:
            nodes.extend(_root_children(session, page, expanded))
    return tuple(nodes)


def _closed_root(session: TuningSession, node: NavNode) -> NavNode:
    """*node* closed, with what its hidden rows would show."""
    if node.id == "layers":
        if is_preset_curation_mode(session.settings.editor_mode):
            return node
        return replace(node, closed_marks=_closed_layer_marks(session))
    if node.id == "layout":
        if session.layout.split or session.layout.washout_guards:
            return node
        return replace(node, label_value=f"{node.label_value}, guards off")
    if node.id in ("post_fx", "overlay"):
        on = sum(
            toggle.id == TOGGLE_ENABLED and toggle.active
            for child in _root_children(session, _ROOTS_BY_ID[node.id], _EVERY_ID)
            for toggle in child.toggles
        )
        return replace(node, label_value=f"{on} on") if on else node
    return node


def _closed_layer_marks(session: TuningSession) -> tuple[NavToggle, ...]:
    """The worst problem or notice among the layers, then the soloed layer."""
    marks: list[NavToggle] = []
    issues = {slot: layer_issues(session, slot) for slot in session.layer_z_order}
    problems = [slot for slot, found in issues.items() if found.problems]
    affected = problems or [slot for slot, found in issues.items() if found.count]
    if affected:
        slot = affected[0]
        if len(affected) > 1:
            noun = "Problems" if problems else "Notices"
            detail = (
                f"{noun} on {len(affected)} layers\n"
                f"Click to go to the first, on {_layer_name(session, slot)}"
            )
        elif issues[slot].count > 1:
            noun = "problem" if problems else "notice"
            detail = (
                f"{_layer_name(session, slot)}: multiple {noun}s\n"
                f"Click to go to the first {noun}"
            )
        else:
            detail = f"{_layer_name(session, slot)}: {layer_issues_tooltip(issues[slot])}"
        marks.append(
            NavToggle(
                TOGGLE_WARN if problems else TOGGLE_NOTICE,
                True,
                detail=detail,
                slot=slot,
            )
        )
    if session.solo_slot in issues:
        soloed = _layer_name(session, session.solo_slot)
        marks.append(
            NavToggle(
                TOGGLE_SOLO,
                True,
                detail=f"{soloed} is soloed: click to end solo",
                slot=session.solo_slot,
            )
        )
    return tuple(marks)


def open_ids_for(page_id: str) -> frozenset[str]:
    """What to open to show *page_id* and the pages under it, and no more.

    A config page or a timeline row page has no navigator row, so nothing opens.
    """
    if is_config_page(page_id) or timeline_row_slot_of(page_id) is not None:
        return frozenset()
    return frozenset(ancestor_ids(page_id)) | {page_id}


def initial_selected_id(session: TuningSession) -> str:
    """The navigator row selected when a project opens.

    Layout > Mixer, so the layers' balance and the output are the first
    page. Preset curation keeps Layers, its only root.
    """
    if is_preset_curation_mode(session.settings.editor_mode):
        return DEFAULT_SELECTED_ID
    return "layout.mixer"


def initial_expanded_ids(session: TuningSession) -> frozenset[str]:
    """Navigator ids open when a project opens.

    Layers and Layout are always open. Another root starts open when its own
    on/off switch is on or any of its child rows' switches is on. Layer rows
    start closed.
    """
    expanded = set(DEFAULT_EXPANDED_IDS)
    expanded.add("layout")
    for node in build_navigator(session, (*TOP_LEVEL_IDS, TEXT_LAYERS_ID)):
        if node.id == "layers" or node.parent_id == "layers":
            continue
        if any(
            toggle.id == TOGGLE_ENABLED and toggle.active for toggle in node.toggles
        ):
            expanded |= ancestor_ids(node.id) or {node.id}
    return frozenset(expanded)


class _EveryId(Collection[str]):
    """An expanded set that holds every id, so one build opens every node."""

    def __contains__(self, item: object) -> bool:
        return True

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0


_EVERY_ID = _EveryId()


def all_navigator_ids(session: TuningSession) -> frozenset[str]:
    """Every navigator id that would show with all of its ancestors open."""
    return frozenset(node.id for node in build_navigator(session, _EVERY_ID))


@dataclass(frozen=True)
class PageStatus:
    """Why an inspector page has no effect or refuses edits.

    ``off_by`` and ``locked_by`` name the nearest page, the page itself or a
    parent that owns it, whose on/off switch is off or that is locked.
    """

    off_by: str | None = None
    locked_by: str | None = None


def page_nodes(
    session: TuningSession, node_id: str, nodes: Sequence[NavNode] | None = None
) -> Sequence[NavNode]:
    """Nodes that hold the page *node_id* and its parents.

    *nodes*, the navigator's rows this frame, when they hold it. They do not
    when compact sections leave a layer's pages out, or when a press earlier
    in the frame opened a page under a closed row.
    """
    if nodes is not None and any(node.id == node_id for node in nodes):
        return nodes
    return build_navigator(session, ancestor_ids(node_id))


def _page_chain(
    session: TuningSession,
    node_id: str,
    nodes: Sequence[NavNode] | None,
) -> list[NavNode]:
    """The page's navigator node, then each parent's, nearest first.

    A timeline row page has no node and follows Timeline. *nodes* is a
    navigator already built this frame, used when it holds the page.
    """
    if timeline_row_slot_of(node_id) is not None:
        node_id = "timeline"
    chain = [node_id]
    parent = parent_id_of(node_id)
    while parent is not None:
        chain.append(parent)
        parent = parent_id_of(parent)
    by_id = {node.id: node for node in page_nodes(session, node_id, nodes)}
    return [by_id[chain_id] for chain_id in chain if chain_id in by_id]


def page_status(
    session: TuningSession,
    node_id: str,
    nodes: Sequence[NavNode] | None = None,
) -> PageStatus:
    """Off and locked owners for the inspector page *node_id*.

    A timeline row page follows Timeline. An inert switch (layer visibility
    while the timeline owns it) does not count, and config pages have none.
    """
    off_by: str | None = None
    locked_by: str | None = None
    for node in _page_chain(session, node_id, nodes):
        name = " ".join(node.label.split())
        toggles = {toggle.id: toggle for toggle in node.toggles}
        switch = toggles.get(TOGGLE_ENABLED)
        if (
            off_by is None
            and switch is not None
            and not switch.active
            and not switch.inert
        ):
            off_by = name
        lock = toggles.get(TOGGLE_LOCK)
        if locked_by is None and lock is not None and lock.active:
            locked_by = name
    return PageStatus(off_by=off_by, locked_by=locked_by)


# Title-line icons, in the navigator's column order.
_PAGE_TOGGLE_ORDER = (
    TOGGLE_WARN,
    TOGGLE_NOTICE,
    TOGGLE_HOLD,
    TOGGLE_PLACED,
    TOGGLE_ENABLED,
    *(toggle_id for toggle_id in SPECIAL_TOGGLES if toggle_id != TOGGLE_ADD),
    TOGGLE_LOCK,
)


@dataclass(frozen=True)
class PageToggle:
    """A navigator on/off, solo, preview, or lock icon that acts for an inspector page.

    ``owner_id`` is the nearest node, the page itself or a parent, that
    carries the icon, and ``owner_label`` its name.
    """

    toggle: NavToggle
    owner_id: str
    owner_label: str


_LAYOUT_MODE_PAGES = frozenset({"layout", "layout.mixer"})


def page_toggles(
    session: TuningSession,
    node_id: str,
    nodes: Sequence[NavNode] | None = None,
) -> tuple[PageToggle, ...]:
    """The information, on/off, solo or preview, then lock icons that act
    for the inspector page *node_id*, in the navigator's column order.

    Each comes from the nearest node in the page's chain that has it, so a
    Post-FX child page acts on Post-FX, a layer page solos its layer, and a
    card's on/off acts on the card while its preview and lock are Overlay's.
    Config pages and preset curation have none.
    """
    if is_preset_curation_mode(session.settings.editor_mode):
        return ()
    found: dict[str, PageToggle] = {}
    for node in _page_chain(session, node_id, nodes):
        for toggle in node.toggles:
            # Layout's child pages each belong to one mode, so only Layout's
            # own page and the Mixer, listed in both, carry the stack / split
            # switch.
            if toggle.id == TOGGLE_LAYOUT_MODE and node_id not in _LAYOUT_MODE_PAGES:
                continue
            if toggle.id in _PAGE_TOGGLE_ORDER and toggle.id not in found:
                found[toggle.id] = PageToggle(
                    toggle, node.id, " ".join(node.label.split())
                )
    return tuple(found[key] for key in _PAGE_TOGGLE_ORDER if key in found)


def live_layer_toggle(toggle: NavToggle, showing: bool) -> NavToggle:
    """*toggle* as drawn: an owned layer on/off is lit while the layer shows
    at the playhead (*showing*), not while its switch is on. Others as they are."""
    if toggle.owner is None:
        return toggle
    return replace(toggle, active=showing)


def owned_toggle_tooltip(toggle: NavToggle) -> str:
    """Hover text for a layer on/off the timeline or its stem owns, drawn
    through ``live_layer_toggle``: who decides, and whether it shows now."""
    from cleave.viz.layer_visibility import VisibilityOwner

    if toggle.detail:
        return f"{toggle.detail}: {'showing' if toggle.active else 'hidden'}"
    if toggle.owner is VisibilityOwner.TIMELINE:
        now = "showing" if toggle.active else "hidden at the playhead"
        return f"The timeline decides when this layer shows: {now}"
    now = "Shows while its stem plays" if toggle.active else "Hidden while its stem is quiet"
    return f"{now} (Layout > Automatic layer visibility). Click to turn off"


def navigator_row_bright(node: NavNode) -> bool:
    """True for rows drawn in the value colour: roots and the layer rows."""
    return node.depth == 0 or node.parent_id == "layers"


def navigator_row_text_color(
    node: NavNode, *, selected: bool, moving: bool
) -> tuple[int, int, int]:
    """Label colour for a navigator row.

    A layer in move mode wins. The selected row, roots, and layer rows are
    ``value``; the selected row's band sets it apart.
    """
    if moving:
        return palette().move_mode
    return palette().value if selected or navigator_row_bright(node) else palette().label


def navigator_tree_rails(nodes: Sequence[NavNode]) -> tuple[tuple[bool, ...], ...]:
    """Tree rails for each row of *nodes*, in the same order.

    A row has one entry per depth level, so a root has none. Entry ``k`` is true
    while the branch at depth ``k + 1`` continues below this row. The last entry
    is the row's own branch: true for a tee, false for a closing elbow.
    """
    continues: set[int] = set()
    rails: list[tuple[bool, ...]] = []
    for node in reversed(nodes):
        continues = {depth for depth in continues if depth <= node.depth}
        rails.append(
            tuple(depth in continues for depth in range(1, node.depth + 1))
        )
        continues.add(node.depth)
    return tuple(reversed(rails))


def _root_node(session: TuningSession, page: NavPage) -> NavNode:
    return NavNode(
        id=page.id,
        label=page.label,
        depth=0,
        expandable=True,
        label_value=session.layout.mode.upper() if page.id == "layout" else "",
        toggles=_page_row_toggles(session, page, page),
    )


def add_text_layer_toggle(*, locked: bool) -> NavToggle:
    """The + that adds a text layer, on the Text Layers row and at the end of
    the text layers' tabs."""
    return NavToggle(
        TOGGLE_ADD,
        True,
        locked,
        detail="Locked: unlock Overlay to add a text layer"
        if locked
        else "Add text layer",
    )


def _page_row_toggles(
    session: TuningSession, root: NavPage, page: NavPage
) -> tuple[NavToggle, ...]:
    """The on/off, special, then lock icons ``NavPage`` gives *page*'s row.

    *root*'s lock refuses its children's switches too.
    """
    locked = root.block is not None and getattr(session, root.block).locked
    toggles: list[NavToggle] = []
    if page.switch is not None:
        toggles.append(
            NavToggle(TOGGLE_ENABLED, attrgetter(page.switch)(session), locked)
        )
    if page.id == TEXT_LAYERS_ID:
        toggles.append(add_text_layer_toggle(locked=locked))
    elif page.special == TOGGLE_ADD:
        if not is_preset_curation_mode(session.settings.editor_mode):
            full = len(session.layer_z_order) >= MAX_LAYER_COUNT
            toggles.append(NavToggle(TOGGLE_ADD, True, full))
    elif page.special == TOGGLE_LAYOUT_MODE:
        toggles.append(NavToggle(TOGGLE_LAYOUT_MODE, session.layout.split, locked))
    elif page.special == TOGGLE_PREVIEW:
        # Changes nothing in the project, so the lock leaves it alone.
        toggles.append(NavToggle(TOGGLE_PREVIEW, session.overlay_preview))
    if page.block is not None:
        toggles.append(NavToggle(TOGGLE_LOCK, locked))
    return tuple(toggles)


def _static_children(session: TuningSession, root: NavPage) -> tuple[NavNode, ...]:
    return tuple(
        NavNode(
            id=page.id,
            label=page.label,
            depth=1,
            parent_id=root.id,
            toggles=_page_row_toggles(session, root, page),
        )
        for page in _visible_children(session, root)
    )


def _root_children(
    session: TuningSession, root: NavPage, expanded: Collection[str]
) -> tuple[NavNode, ...]:
    """The rows under *root*: its fixed pages, and under Text Layers, which
    Overlay ends with, each text layer while it is open."""
    children = _static_children(session, root)
    if root.id != "overlay":
        return children
    text_layers = _text_layer_nodes(session)
    *cards, group = children
    group = replace(group, expandable=bool(text_layers), hang_twisty=True)
    if TEXT_LAYERS_ID in expanded:
        return (*cards, group, *text_layers)
    on = sum(layer.enabled for layer in session.overlays.text_layers)
    return (*cards, replace(group, label_value=f"{on} on" if on else ""))


def clip_count_text(count: int) -> str:
    """How many clips a text layer holds, in words."""
    if not count:
        return "no clips"
    return "1 clip" if count == 1 else f"{count} clips"


def _text_layer_nodes(session: TuningSession) -> tuple[NavNode, ...]:
    """A row for each text layer, front to back."""
    overlays = session.overlays
    return tuple(
        NavNode(
            id=overlay_node_id(text_layer_key(layer.id)),
            label=text_layer_label(layer),
            label_value=clip_count_text(len(layer.clips)),
            depth=2,
            parent_id=TEXT_LAYERS_ID,
            toggles=(NavToggle(TOGGLE_ENABLED, layer.enabled, overlays.locked),),
            draggable=True,
            drag_blocked=overlays.locked,
        )
        for layer in overlays.text_layers
    )


def _visible_children(session: TuningSession, root: NavPage) -> tuple[NavPage, ...]:
    return tuple(
        page
        for page in root.children
        if page.mode is None or page.mode == session.layout.mode
    )


def _layer_children(
    session: TuningSession, expanded: Collection[str], layer_pages: bool
) -> tuple[NavNode, ...]:
    curation = is_preset_curation_mode(session.settings.editor_mode)
    nodes: list[NavNode] = []
    for slot in _child_slots(session):
        node = _layer_node(session, slot, expandable=not curation and layer_pages)
        if node.expandable and node.id in expanded:
            nodes.append(node)
            nodes.extend(layer_page_nodes(session, slot))
        elif curation:
            nodes.append(node)
        else:
            nodes.append(replace(node, label_value=_effects_on_text(session, slot)))
    return tuple(nodes)


def _child_slots(session: TuningSession) -> tuple[str, ...]:
    if is_preset_curation_mode(session.settings.editor_mode):
        focus = curation_focus_slot(session)
        if focus is None:
            return ()
        return (focus,)
    return tuple(session.layer_z_order)


def _layer_node(session: TuningSession, slot: str, *, expandable: bool) -> NavNode:
    layer = session.layers[slot]
    index = session.layer_z_order.index(slot)
    curation = is_preset_curation_mode(session.settings.editor_mode)
    number = str(index + 1)
    return NavNode(
        id=layer_node_id(slot),
        label=f"{number}  {stem_overlay_header(layer.stem)}",
        depth=1,
        parent_id="layers",
        expandable=expandable,
        slot=slot,
        toggles=(
            _curation_toggles(session, slot)
            if curation
            else _layer_toggles(session, slot)
        ),
        draggable=not curation,
        drag_blocked=layer.locked,
        handle_text="" if curation else number,
    )


def _effects_on_text(session: TuningSession, slot: str) -> str:
    """How many of *slot*'s effects are on, for its closed row; empty for none.
    Its Colour settings count as one while they change the picture."""
    layer = session.layers[slot]
    on = sum(
        layer.effects.get(effect.effect_id, {}).get(effect.driver_slug, 0) > 0
        for effect in effect_roster(layer.stem)
    )
    on += not layer.colour.neutral
    if not on:
        return ""
    return "1 effect" if on == 1 else f"{on} effects"


def _curation_toggles(session: TuningSession, slot: str) -> tuple[NavToggle, ...]:
    """The layer's controls in preset curation, only those out of the ordinary:
    off, soloed, or locked. Anything else would be a distraction there."""
    layer = session.layers[slot]
    toggles: list[NavToggle] = []
    if not layer.enabled:
        toggles.append(NavToggle(TOGGLE_ENABLED, False, layer.locked))
    if session.solo_slot == slot:
        toggles.append(NavToggle(TOGGLE_SOLO, True))
    if layer.locked:
        toggles.append(NavToggle(TOGGLE_LOCK, True))
    return tuple(toggles)


def placed_mark_tooltip(*, split: bool) -> str:
    """Hover text for the icon that marks a placed layer, under a *split* Layout or a stack."""
    if split:
        where = "sits in its own box over the split, not part of it"
    else:
        where = "sits in its own box on the frame"
    return f"Placed layer: {where}. Click to open Placement"


def preset_preview_tooltip(owner: str) -> str:
    """Hover text for the pause icon while *owner* (such as "1 Drums") previews."""
    return f"{owner} is previewing presets: click to resume preset switching."


def _layer_name(session: TuningSession, slot: str) -> str:
    """*slot*'s number and stem, such as "1 Drums"."""
    header = stem_overlay_header(session.layers[slot].stem)
    return f"{session.layer_z_order.index(slot) + 1} {header}"


def _layer_switch_detail(session: TuningSession, slot: str) -> str:
    """Why *slot*'s on/off does not tell the whole story: another layer's solo
    hides it, or an override holds it over the timeline. Empty otherwise."""
    timeline = session.timeline
    if session.solo_slot is not None:
        # A layer its own switch keeps out is hidden with or without the solo.
        counts = timeline.enabled or session.layers[slot].enabled
        if session.solo_slot == slot or not counts:
            return ""
        return f"Hidden while {_layer_name(session, session.solo_slot)} is soloed"
    recorded = timeline.recording and slot in timeline.record_baseline
    if timeline.enabled and slot in timeline.override_slots and not recorded:
        return "Taken over from the timeline"
    return ""


def _layer_toggles(session: TuningSession, slot: str) -> tuple[NavToggle, ...]:
    from cleave.viz.layer_visibility import layer_visibility_owner

    layer = session.layers[slot]
    lead: list[NavToggle] = []
    issues = layer_issues(session, slot)
    if issues.count:
        lead.append(
            NavToggle(
                TOGGLE_WARN if issues.problems else TOGGLE_NOTICE,
                True,
                detail=layer_issues_tooltip(issues),
            )
        )
    if switching_held(session, slot):
        owner = _layer_name(session, slot)
        lead.append(
            NavToggle(
                TOGGLE_HOLD, True, layer.locked, detail=preset_preview_tooltip(owner)
            )
        )
    if layer.placed:
        lead.append(
            NavToggle(
                TOGGLE_PLACED,
                True,
                detail=placed_mark_tooltip(split=session.layout.split),
            )
        )
    return tuple(lead) + (
        NavToggle(
            TOGGLE_ENABLED,
            layer.enabled,
            layer.locked,
            inert=session.timeline.enabled,
            detail=_layer_switch_detail(session, slot),
            owner=layer_visibility_owner(session, slot),
        ),
        NavToggle(TOGGLE_SOLO, session.solo_slot == slot),
        NavToggle(TOGGLE_LOCK, layer.locked),
    )


_PROBLEM_PAGES = {
    ProblemPage.MILKDROP_PRESET: LAYER_PAGE_MILKDROP_PRESET,
    ProblemPage.PRESET_LIST: LAYER_PAGE_PRESET_LIST,
    ProblemPage.EFFECTS: LAYER_PAGE_EFFECTS,
}


@dataclass(frozen=True)
class ProblemTarget:
    """Where a layer problem or notice is dealt with: a page, and a row on it."""

    page_id: str
    row: RowDescriptor | None = None


def issue_target(
    session: TuningSession, slot: str, issue: LayerProblem | LayerNotice
) -> ProblemTarget:
    """Page, and row on it, where *issue* on the layer at *slot* is dealt with.

    When that page is hidden the target falls back to Milkdrop Preset with
    no row, since the issue's row is not on it.
    """
    page = _PROBLEM_PAGES[issue.page]
    if not _layer_page_visible(session, slot, page):
        return ProblemTarget(layer_page_node_id(slot, LAYER_PAGE_MILKDROP_PRESET))
    row = (
        None
        if issue.row is None
        else RowDescriptor(issue.row, slot=slot, preset_index=issue.preset_index)
    )
    return ProblemTarget(layer_page_node_id(slot, page), row)


def switching_held(session: TuningSession, slot: str) -> bool:
    """True while browsing has paused the layer's preset switching."""
    layer = session.layers[slot]
    return layer.switching_paused and layer.preset_switching == "on"


def _layer_page_visible(session: TuningSession, slot: str, page: str) -> bool:
    if page == LAYER_PAGE_PRESET_LIST:
        return session.layers[slot].preset_switching_trigger != "off"
    return True


def layer_page_nodes(session: TuningSession, slot: str) -> tuple[NavNode, ...]:
    """Page rows under *slot*, as the navigator shows them while it is open."""
    return tuple(
        NavNode(
            id=layer_page_node_id(slot, page.id),
            label=page.label,
            depth=2 if page.parent is None else 3,
            parent_id=parent_id_of(layer_page_node_id(slot, page.id)),
            slot=slot,
        )
        for page in LAYER_PAGES
        if _layer_page_visible(session, slot, page.id)
    )


@dataclass(frozen=True)
class PageTab:
    """One tab on the inspector title's icon line: a page in the open page's
    group, its short *label*, and whether it is the open page, or holds it. *compact*,
    when set, is a shorter label the title line falls back to, for every
    tab at once, when the labels do not fit. An empty one drops the tab."""

    page_id: str
    label: str
    active: bool
    compact: str | None = None


def page_tabs(session: TuningSession, node_id: str) -> tuple[PageTab, ...]:
    """Tabs for *node_id*'s root or layer and the pages under it, shown on
    that root or layer page and on every page under it.

    The first tab, Main, is the root or layer page itself. A root then lists its child pages the navigator shows (Layout's Mixer, then
    Guards in stack or Regions in split). Layers has no Main and lists one tab per layer,
    its number in the stack and its stem (1 Drums), with the number alone as
    the compact label. A layer lists its Milkdrop Preset
    page, its Preset List while preset switching is on, then its Effects and
    Placement pages. The open page's tab is active. Timeline strip rows, Settings, Project, and Presets
    pages, and every page in preset curation, have none.

    Overlay's Text tab opens Text Layers, and is lit there and on every text
    layer's page, where ``page_subtabs`` lists them.
    """
    if is_preset_curation_mode(session.settings.editor_mode):
        return ()
    slot = layer_slot_of(node_id)
    if slot is not None:
        if slot not in session.layers:
            return ()
        main_id = layer_node_id(slot)
        pages = tuple(
            (layer_page_node_id(slot, page.id), page.tab_label)
            for page in LAYER_PAGES
            if _layer_page_visible(session, slot, page.id)
        )
    elif timeline_row_slot_of(node_id) is not None:
        return ()
    elif node_id == "layers":
        return _layers_tabs(session)
    else:
        main_id = root_id(node_id)
        root = _ROOTS_BY_ID.get(main_id)
        pages = () if root is None else tuple(
            (page.id, page.tab_label) for page in _visible_children(session, root)
        )
    if not pages:
        return ()
    # A narrow inspector drops Main, whose page the breadcrumb also opens.
    main = PageTab(main_id, _MAIN_TAB_LABEL, main_id == node_id, compact="")
    return (
        main,
        *(
            PageTab(
                page_id,
                label,
                page_id == node_id
                or (page_id == TEXT_LAYERS_ID and _is_text_page(node_id)),
            )
            for page_id, label in pages
        ),
    )


def _is_text_page(node_id: str) -> bool:
    return text_layer_id_of(overlay_item_of(node_id)) is not None


def shows_text_layer_tabs(session: TuningSession, node_id: str) -> bool:
    """Whether the page has the text layers' tabs, which end with their +."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return False
    return node_id == TEXT_LAYERS_ID or _is_text_page(node_id)


def short_text_layer_name(label: str) -> str:
    """*label*, cut where it is too long for a tab or a row."""
    if len(label) <= _TEXT_TAB_LENGTH:
        return label
    return f"{label[: _TEXT_TAB_LENGTH - 1].rstrip()}…"


def page_subtabs(session: TuningSession, node_id: str) -> tuple[PageTab, ...]:
    """The tabs under the page tabs: one for each text layer, in the
    navigator's order, on Text Layers and every text layer's page. They wrap
    onto as many lines as they need, so none is left out. Any other page has
    none."""
    if not shows_text_layer_tabs(session, node_id):
        return ()
    tabs: list[PageTab] = []
    for node in _text_layer_nodes(session):
        tabs.append(PageTab(node.id, short_text_layer_name(node.label), node.id == node_id))
    return tuple(tabs)


def layer_tab_label(session: TuningSession, slot: str) -> str:
    """A layer's number in the stack and its stem, as its tab shows it (1 Drums)."""
    return _layer_name(session, slot)


def _layers_tabs(session: TuningSession) -> tuple[PageTab, ...]:
    return tuple(
        PageTab(
            layer_node_id(slot),
            layer_tab_label(session, slot),
            False,
            compact=str(index + 1),
        )
        for index, slot in enumerate(session.layer_z_order)
    )
