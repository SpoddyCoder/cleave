"""Navigator tree for the shell.

Nodes are data only. This module does not draw or read keyboard state.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass, replace
from operator import attrgetter
from typing import TYPE_CHECKING

from cleave.effects.registry import effect_roster
from cleave.layer_names import text_tag, visualizer_tag
from cleave.layer_order import (
    POST_FX_LINE,
    SPLIT_SCREEN,
    text_layer_id_of,
    text_layer_key,
)
from cleave.stems import stem_phrase
from cleave.viz.config_pages import is_config_page
from cleave.viz.editor_mode_controls import curation_focus_slot, is_preset_curation_mode
from cleave.viz.layer_problems import (
    LayerNotice,
    LayerProblem,
    ProblemPage,
    layer_issues,
    layer_issues_tooltip,
)
from cleave.viz.row_kinds import RowDescriptor
from cleave.viz.strip_rows import (
    EMPTY_SPLIT_HINT,
    split_count,
    GUARDS_IDLE_REASON,
    LayerRow,
    is_text_key,
    layer_rows,
    listed_keys,
    row_name,
)
from cleave.viz.text_items import (
    current_text_clip,
    find_text_layer,
    first_words,
    selected_text_clips,
    text_layer_detail,
)
from cleave.viz.theme import palette

if TYPE_CHECKING:
    from cleave.viz.session import LayerRuntime, TuningSession


LAYER_ID_PREFIX = "layer:"
# A text layer's page, before its key: ``layers.text_layer:<id>``, then
# ``:<page>`` for a page under it, ``:clip`` for the page of its clip on show,
# and ``:clip:<page>`` for one under that. Clip pages have no navigator row.
TEXT_ID_PREFIX = "layers."
_TEXT_CLIP = "clip"
# Inspector page of one timeline strip row. It has no navigator row.
TIMELINE_ROW_ID_PREFIX = "timeline.row:"
DEFAULT_SELECTED_ID = "layers"
DEFAULT_EXPANDED_IDS = frozenset({"layers"})
# The ImGui atlas must include these; the default Latin range draws them as "?".
TWISTY_EXPANDED = "▾"
TWISTY_COLLAPSED = "▸"

TOGGLE_ENABLED = "enabled"
TOGGLE_SOLO = "solo"
TOGGLE_LOCK = "lock"
TOGGLE_ADD = "add"
TOGGLE_HOLD = "hold"
TOGGLE_WARN = "warn"
TOGGLE_NOTICE = "notice"
TOGGLE_PLACED = "placed"
TOGGLE_HIDDEN = "hidden"
# Icons that tell you something about a layer, left of its controls and drawn
# with no box. A press opens or ends what they report.
INFO_TOGGLES = frozenset(
    {TOGGLE_WARN, TOGGLE_NOTICE, TOGGLE_HOLD, TOGGLE_PLACED, TOGGLE_HIDDEN}
)
# Controls that share the column between on/off and lock: the one control
# special to a row, so a row has at most one of them.
SPECIAL_TOGGLES = (TOGGLE_SOLO, TOGGLE_ADD)

LAYER_PAGE_MILKDROP_PRESET = "milkdrop_preset"
LAYER_PAGE_PRESET_LIST = "preset_list"
LAYER_PAGE_EFFECTS = "effects"
LAYER_PAGE_PLACEMENT = "placement"

TEXT_PAGE_STYLE = "style"
TEXT_PAGE_PLACEMENT = "placement"
TEXT_PAGE_ANIMATION = "animation"


@dataclass(frozen=True)
class NavPage:
    """What one navigator page is called and which controls its row carries.

    The rules these follow are under Navigator rows in live-tuning-ui.md.
    ``tab`` is the page's name on the inspector's tabs where the label is too
    long. ``switch`` is the session path of the on/off value for a page that
    can be bypassed. ``special`` is the control in the middle column.
    ``lock``, on a root, is the session path of the lock that covers the root
    and its children; only the root's row carries it. ``idle`` says why the page
    has nothing to act on now, or is empty: its row stays, dimmed, with its switch
    held. ``parent`` is the layer page a
    layer page sits under, or None for the layer itself.
    """

    id: str
    label: str
    tab: str = ""
    switch: str | None = None
    special: str | None = None
    lock: str | None = None
    idle: Callable[[TuningSession], str] | None = None
    parent: str | None = None
    children: tuple[NavPage, ...] = ()

    @property
    def tab_label(self) -> str:
        return self.tab or self.label


MIXER_ID = "mixer"
WASHOUT_GUARDS_ID = "mixer.washout_guards"
SPLIT_SCREEN_PAGE_ID = "split_screen"
SPLIT_SCREEN_ANIMATION_ID = "split_screen.animation"

# The Mixer, the page you reach for most, then the rest in the order the frame
# is built. Post-FX children are in the order the passes run
# (``frame_finish.finish_content_frame``).
NAV_ROOTS: tuple[NavPage, ...] = (
    NavPage(
        MIXER_ID,
        "Mixer",
        lock="mixer_locked",
        children=(
            NavPage(
                WASHOUT_GUARDS_ID,
                "Washout Guards",
                tab="Guards",
                switch="layout.washout_guards",
                idle=lambda session: "" if session.guards_act else GUARDS_IDLE_REASON,
            ),
        ),
    ),
    NavPage(
        SPLIT_SCREEN_PAGE_ID,
        "Split Screen",
        switch="layout.split",
        lock="layout.locked",
        children=(NavPage(SPLIT_SCREEN_ANIMATION_ID, "Animation"),),
    ),
    NavPage("layers", "Layers", special=TOGGLE_ADD),
    NavPage(
        "timeline",
        "Timeline",
        lock="timeline.locked",
        children=(
            NavPage("timeline.grid", "Beat / Bar Grid", tab="Grid"),
            NavPage("timeline.visualizer_cuts", "Visualizer Cuts", tab="Cuts"),
            NavPage("timeline.song_markers", "Song Markers", tab="Markers"),
        ),
    ),
    NavPage(
        "post_fx",
        "Post-FX",
        lock="post_fx.locked",
        children=(
            NavPage("post_fx.mirror", "Mirror", switch="post_fx.mirror.enabled"),
            NavPage("post_fx.bloom", "Bloom", switch="post_fx.bloom.enabled"),
            NavPage("post_fx.colour", "Colour", switch="post_fx.colour.enabled"),
            NavPage("post_fx.fade", "Fade", switch="post_fx.fade.enabled"),
        ),
    ),
)

# Pages under each visualizer. Its own row carries their controls.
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

# Pages under each text layer, for the look of every clip on it, and under the
# page of its clip on show, for the look of that clip or the selected ones.
TEXT_PAGES: tuple[NavPage, ...] = (
    NavPage(TEXT_PAGE_STYLE, "Style"),
    NavPage(TEXT_PAGE_PLACEMENT, "Placement"),
    NavPage(TEXT_PAGE_ANIMATION, "Animation"),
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

    ``id`` is ``TOGGLE_ENABLED``, ``TOGGLE_SOLO``, ``TOGGLE_LOCK``,
    ``TOGGLE_ADD``, ``TOGGLE_HOLD``, ``TOGGLE_WARN``, ``TOGGLE_NOTICE``,
    ``TOGGLE_PLACED``, or ``TOGGLE_HIDDEN``, on a layer behind the split
    screen. ``active`` is on, soloed, or locked. A hold
    toggle is present only while the layer's preset switching is held, a warn
    toggle only while the layer has a problem, and a notice toggle only while
    it has notices and no problem; all are always active, and a warn or
    notice toggle's ``detail`` is its tooltip, naming the one issue or
    saying there are several; a hold toggle's
    names the layer. A placed toggle is present, and active, only on a placed
    layer, with its tooltip in ``detail``. A layer's on/off has a ``detail`` while another layer's
    solo hides it. ``blocked`` is true while the section lock refuses the
    toggle. ``idle`` says why the toggle has nothing to act on, which refuses it
    too.
    """

    id: str
    active: bool
    blocked: bool = False
    detail: str = ""
    idle: str = ""
    # On the closed Layers row, the layer whose icon this is.
    slot: str | None = None

    @property
    def refused(self) -> bool:
        """Whether a press on it does nothing."""
        return self.blocked or bool(self.idle)


@dataclass(frozen=True)
class NavNode:
    id: str
    label: str
    depth: int
    parent_id: str | None = None
    expandable: bool = False
    # The visualizer a row or page belongs to, or None on any other row.
    slot: str | None = None
    # The layer whose own row this is, by its key (``strip_rows``). None on the
    # pages under it and on every other row.
    row_key: str | None = None
    # The Post-FX line among the layers: not a page, and no stop for the keys.
    is_line: bool = False
    # The split screen among the layers, over its visualizers. Its row shows
    # Split Screen, and has no page of its own (``shown_page_id``).
    is_split_screen: bool = False
    # A row under the split screen's: a visualizer in it, or a page of one.
    in_split: bool = False
    # Drawn faint: the line while no Post-FX effect is on, and a page with
    # nothing to act on (``NavPage.idle``).
    dimmed: bool = False
    # Drawn after the label in the value colour: a text layer's name, and what a
    # closed row hides, as in
    # "Post-FX: 2 on". The label itself stays the page's name.
    label_value: str = ""
    # Hover text for the row, for a label that does not say enough. Empty for none.
    tooltip: str = ""
    toggles: tuple[NavToggle, ...] = ()
    # What the layers under a closed Layers row, or a folded split screen, would
    # show: a problem or notice and a solo. Not ``toggles``: they act on a layer, not on this page.
    closed_marks: tuple[NavToggle, ...] = ()
    # Leading drag handle that reorders the row; blocked draws it inert.
    draggable: bool = False
    drag_blocked: bool = False
    # Start of the label that belongs to the drag handle: it washes and
    # takes the press with the handle (a layer's ``VIZ 1`` or ``TXT 1``).
    handle_text: str = ""

    @property
    def name(self) -> str:
        """What the row is called away from the navigator, as in a breadcrumb.
        A text layer's own name is its value, after the tag."""
        return f"{self.label}: {self.label_value}" if self.is_text_row else self.label

    @property
    def drag_key(self) -> str | None:
        """What dragging the row moves: its layer, the Post-FX line, or the split
        screen."""
        if self.is_split_screen:
            return SPLIT_SCREEN
        return POST_FX_LINE if self.is_line else self.row_key

    @property
    def value_mark(self) -> str:
        """What parts the label from its value: a comma after a visualizer's,
        which has a colon already."""
        return "," if self.is_visualizer_row else ":"

    @property
    def is_text_row(self) -> bool:
        """A text layer's own row."""
        return is_text_key(self.row_key)

    @property
    def is_visualizer_row(self) -> bool:
        """A visualizer's own row, not a page under it."""
        return self.row_key is not None and not self.is_text_row


# The Post-FX line's row, which has no page.
POST_FX_LINE_ID = "layers.post_fx_line"
POST_FX_LINE_LABEL = "Post-FX applies below"

# The split screen's row, over the visualizers in it.
SPLIT_SCREEN_ID = "layers.split_screen"
SPLIT_SCREEN_LABEL = "Split screen"

# The first page tab: the root or layer page the other tabs sit under.
_MAIN_TAB_LABEL = "Main"

TOP_LEVEL_IDS: tuple[str, ...] = tuple(root.id for root in NAV_ROOTS)

_HIDDEN_IN_CURATION = frozenset(
    {MIXER_ID, SPLIT_SCREEN_PAGE_ID, "post_fx", "timeline"}
)


def shown_page_id(node_id: str) -> str:
    """The inspector page that shows while *node_id* is selected: its own, but for
    the split screen's row among the layers, which shows Split Screen."""
    return SPLIT_SCREEN_PAGE_ID if node_id == SPLIT_SCREEN_ID else node_id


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
    """Breadcrumb for a timeline row page, such as ``Timeline > VIZ 1: Drums > Clip``.

    Several selected clips that include one on *slot* read ``... > 4 clips``
    on one visualizer, or ``Timeline > 6 clips on 3 visualizers`` across several.
    """
    if slot not in session.layers:
        return "Timeline"
    selection = session.timeline.clip_selection
    if selection.multiple and selection.on_slot(slot):
        slot_count = len(selection.slots())
        if slot_count > 1:
            return f"Timeline > {selection.count} clips on {slot_count} visualizers"
    page = f"{selection.count} clips" if selection.multiple and selection.on_slot(slot) else "Clip"
    return f"Timeline > {row_name(session, slot)} > {page}"


def layer_slot_of(node_id: str) -> str | None:
    """Slot that owns *node_id*, for a layer or a page nested under one."""
    if not node_id.startswith(LAYER_ID_PREFIX):
        return None
    return node_id[len(LAYER_ID_PREFIX) :].partition(":")[0]


def text_key_of(node_id: str) -> str | None:
    """The key of the text layer that owns *node_id*: its own page or one
    under it. None for any other id."""
    return _split_text_id(node_id)[0]


def text_page_of(node_id: str) -> str | None:
    """Look page name in *node_id* (``TEXT_PAGES``), under a text layer or its
    clip. None for either of those itself, or any other id."""
    return _split_text_id(node_id)[2]


def is_text_clip_page(node_id: str) -> bool:
    """Whether *node_id* is about a text layer's clip on show, or the selected
    clips, and not the whole layer."""
    return _split_text_id(node_id)[1]


def text_page_node_id(key: str, page: str) -> str:
    """Navigator id for one page nested under the text layer *key* names."""
    return f"{row_node_id(key)}:{page}"


def text_clip_node_id(key: str, page: str | None = None) -> str:
    """Inspector page id for the clip on show of the text layer *key* names, or
    for one *page* of its look."""
    clip_id = f"{row_node_id(key)}:{_TEXT_CLIP}"
    return clip_id if page is None else f"{clip_id}:{page}"


def text_clip_node_ids(session: TuningSession) -> tuple[str, ...]:
    """The clip pages of every text layer that has a clip."""
    return tuple(
        text_clip_node_id(text_layer_key(layer.id), page)
        for layer in session.text.text_layers
        if layer.clips
        for page in (None, *(page.id for page in TEXT_PAGES))
    )


def text_clip_page_title(session: TuningSession, node_id: str, t_sec: float) -> str:
    """Breadcrumb for a clip page, such as ``Layers > TXT 1: Chorus > Clip 2 > Style``,
    or ``... > 4 clips > Style`` with several selected. *t_sec* is the playhead,
    which picks the clip on show while none is selected."""
    key = text_key_of(node_id) or ""
    layer = find_text_layer(session.text, text_layer_id_of(key) or "")
    if layer is None:
        return "Layers"
    count = len(selected_text_clips(session, key))
    shown = current_text_clip(session, layer, t_sec)
    which = "Clip" if shown is None else f"Clip {layer.clips.index(shown) + 1}"
    crumbs = ["Layers", row_name(session, key), f"{count} clips" if count > 1 else which]
    crumbs += [page.label for page in TEXT_PAGES if page.id == text_page_of(node_id)]
    return " > ".join(crumbs)


def _split_text_id(node_id: str) -> tuple[str | None, bool, str | None]:
    """The text layer's key in *node_id*, whether it is a clip page, and the
    look page's name. None for a key or name it has not."""
    if not node_id.startswith(TEXT_ID_PREFIX):
        return None, False, None
    owner = text_layer_id_of(node_id[len(TEXT_ID_PREFIX) :])
    if owner is None:
        return None, False, None
    # A text layer's id holds no colon.
    parts = owner.partition(":")
    clip = parts[2].partition(":")
    on_clip = clip[0] == _TEXT_CLIP
    page = clip[2] if on_clip else parts[2]
    return text_layer_key(parts[0]), on_clip, page or None


def row_node_id(key: str) -> str:
    """Navigator id for the page of the layer *key* names, whatever its type."""
    return f"{TEXT_ID_PREFIX}{key}" if is_text_key(key) else layer_node_id(key)


def row_key_of(node_id: str) -> str | None:
    """The key of the layer that owns *node_id*, whatever its type: its own
    page or one under it. None for any other id."""
    return layer_slot_of(node_id) or text_key_of(node_id)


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
    text_key = text_key_of(node_id)
    if text_key is not None:
        if text_page_of(node_id) is None:
            return row_node_id(text_key) if is_text_clip_page(node_id) else "layers"
        if is_text_clip_page(node_id):
            return text_clip_node_id(text_key)
        return row_node_id(text_key)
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
    """Ids that must be open for *node_id*, or the row that stands for it, to
    be visible."""
    ancestors: set[str] = set()
    if is_text_clip_page(node_id):
        # No row of its own: the layer's stands for it.
        node_id = row_node_id(text_key_of(node_id) or "")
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
    pages: bool = True,
    hidden: Collection[str] = (),
    split_open: bool = True,
) -> tuple[NavNode, ...]:
    """Visible navigator rows for *session*.

    Without *split_open* the split screen's row stands for its visualizers.

    *hidden* are the layers to mark as hidden by the split screen
    (``layer_visibility.hidden_by_split``).

    *expanded* defaults to ``DEFAULT_EXPANDED_IDS``. A node's children are
    included only while its id is in *expanded*. Preset curation omits every
    root except Layers, and keeps one childless layer for the
    curation focus slot. Without *pages* only Layers opens, on the layers
    alone.
    """
    if expanded is None:
        expanded = DEFAULT_EXPANDED_IDS
    visible = frozenset(visible_top_level_ids(session))
    nodes: list[NavNode] = []
    for page in NAV_ROOTS:
        if page.id not in visible:
            continue
        root = _root_node(session, page, expandable=pages or page.id == "layers")
        if not root.expandable or page.id not in expanded:
            nodes.append(_closed_root(session, root))
            continue
        nodes.append(root)
        if page.id == "layers":
            nodes.extend(
                _layer_children(session, expanded, pages, hidden, split_open)
            )
        else:
            nodes.extend(_root_children(session, page))
    return tuple(nodes)


def _closed_root(session: TuningSession, node: NavNode) -> NavNode:
    """*node* closed, with what its hidden rows would show."""
    if node.id == "layers":
        if is_preset_curation_mode(session.settings.editor_mode):
            return node
        return replace(node, closed_marks=_closed_layer_marks(session, session.layer_z_order))
    if node.id == MIXER_ID:
        if not session.guards_act or session.layout.washout_guards:
            return node
        return replace(node, label_value="guards off")
    if node.id == "post_fx":
        on = sum(
            toggle.id == TOGGLE_ENABLED and toggle.active
            for child in _root_children(session, _ROOTS_BY_ID[node.id])
            for toggle in child.toggles
        )
        return replace(node, label_value=f"{on} on") if on else node
    return node


def _closed_layer_marks(
    session: TuningSession, slots: Sequence[str]
) -> tuple[NavToggle, ...]:
    """The worst problem or notice among the visualizers *slots*, then the soloed
    one."""
    marks: list[NavToggle] = []
    issues = {slot: layer_issues(session, slot) for slot in slots}
    problems = [slot for slot, found in issues.items() if found.problems]
    affected = problems or [slot for slot, found in issues.items() if found.count]
    if affected:
        slot = affected[0]
        if len(affected) > 1:
            noun = "Problems" if problems else "Notices"
            detail = (
                f"{noun} on {len(affected)} visualizers\n"
                f"Click to go to the first, on {row_name(session, slot)}"
            )
        elif issues[slot].count > 1:
            noun = "problem" if problems else "notice"
            detail = (
                f"{row_name(session, slot)}: multiple {noun}s\n"
                f"Click to go to the first {noun}"
            )
        else:
            detail = f"{row_name(session, slot)}: {layer_issues_tooltip(issues[slot])}"
        marks.append(
            NavToggle(
                TOGGLE_WARN if problems else TOGGLE_NOTICE,
                True,
                detail=detail,
                slot=slot,
            )
        )
    if session.solo_slot in issues:
        soloed = row_name(session, session.solo_slot)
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
    if is_text_clip_page(page_id):
        page_id = row_node_id(text_key_of(page_id) or "")
    return frozenset(ancestor_ids(page_id)) | {page_id}


def initial_selected_id(session: TuningSession) -> str:
    """The navigator row selected when a project opens.

    The Mixer, so the layers' balance and the output are the first
    page. Preset curation keeps Layers, its only root.
    """
    if is_preset_curation_mode(session.settings.editor_mode):
        return DEFAULT_SELECTED_ID
    return MIXER_ID


def initial_expanded_ids(session: TuningSession) -> frozenset[str]:
    """Navigator ids open when a project opens.

    Layers and the Mixer are always open. Another root starts open when its own
    on/off switch is on or any of its child rows' switches is on. Layer rows
    start closed.
    """
    expanded = set(DEFAULT_EXPANDED_IDS)
    expanded.add(MIXER_ID)
    for node in build_navigator(session, TOP_LEVEL_IDS):
        if root_id(node.id) == "layers":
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
    return frozenset(
        node.id for node in build_navigator(session, _EVERY_ID) if not node.is_line
    )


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
    when compact sections leave pages out, or when a press earlier
    in the frame opened a page under a closed row. A text clip page has no node,
    so its layer's row does for it.
    """
    if is_text_clip_page(node_id):
        node_id = row_node_id(text_key_of(node_id) or "")
    if nodes is not None and any(node.id == node_id for node in nodes):
        return nodes
    return build_navigator(session, ancestor_ids(node_id))


def _page_chain(
    session: TuningSession,
    node_id: str,
    nodes: Sequence[NavNode] | None,
) -> list[NavNode]:
    """The page's navigator node, then each parent's, nearest first.

    A timeline row page has no node and follows Timeline, and a text clip page
    follows its layer. *nodes* is a
    navigator already built this frame, used when it holds the page.
    """
    if timeline_row_slot_of(node_id) is not None:
        node_id = "timeline"
    elif is_text_clip_page(node_id):
        node_id = row_node_id(text_key_of(node_id) or "")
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

    A timeline row page follows Timeline. Config pages have none.
    """
    off_by: str | None = None
    locked_by: str | None = None
    for node in _page_chain(session, node_id, nodes):
        name = " ".join(node.name.split())
        toggles = {toggle.id: toggle for toggle in node.toggles}
        switch = toggles.get(TOGGLE_ENABLED)
        if off_by is None and switch is not None and not switch.active:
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
    """A navigator on/off, solo, or lock icon that acts for an inspector page.

    ``owner_id`` is the nearest node, the page itself or a parent, that
    carries the icon, and ``owner_label`` its name.
    """

    toggle: NavToggle
    owner_id: str
    owner_label: str


def page_toggles(
    session: TuningSession,
    node_id: str,
    nodes: Sequence[NavNode] | None = None,
) -> tuple[PageToggle, ...]:
    """The information, on/off, solo, then lock icons that act
    for the inspector page *node_id*, in the navigator's column order.

    Each comes from the nearest node in the page's chain that has it, so a
    Post-FX child page acts on Post-FX, and a layer page solos its layer.
    Config pages and preset curation have none.
    """
    if is_preset_curation_mode(session.settings.editor_mode):
        return ()
    found: dict[str, PageToggle] = {}
    for node in _page_chain(session, node_id, nodes):
        for toggle in node.toggles:
            if toggle.id in _PAGE_TOGGLE_ORDER and toggle.id not in found:
                found[toggle.id] = PageToggle(
                    toggle, node.id, " ".join(node.name.split())
                )
    return tuple(found[key] for key in _PAGE_TOGGLE_ORDER if key in found)


def navigator_row_bright(node: NavNode) -> bool:
    """True for rows drawn in the value colour: roots, the layer rows, and the
    split screen's."""
    return node.depth == 0 or node.row_key is not None or node.is_split_screen


def navigator_row_text_color(
    node: NavNode, *, selected: bool, moving: bool
) -> tuple[int, int, int]:
    """Label colour for a navigator row.

    A layer in move mode wins, then the selected row, then a dimmed one, which
    is ``disabled``. The selected row, roots, and layer rows are
    ``value``; the selected row's band sets it apart.
    """
    if moving:
        return palette().move_mode
    if node.dimmed and not selected:
        return palette().disabled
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


def _root_node(
    session: TuningSession, page: NavPage, *, expandable: bool
) -> NavNode:
    return NavNode(
        id=page.id,
        label=page.label,
        depth=0,
        expandable=expandable,
        toggles=_page_row_toggles(session, page, page),
    )


def _page_row_toggles(
    session: TuningSession, root: NavPage, page: NavPage
) -> tuple[NavToggle, ...]:
    """The on/off, special, then lock icons ``NavPage`` gives *page*'s row.

    *root*'s lock refuses its children's switches too.
    """
    locked = root.lock is not None and attrgetter(root.lock)(session)
    toggles: list[NavToggle] = []
    if page.switch is not None:
        toggles.append(
            NavToggle(
                TOGGLE_ENABLED,
                attrgetter(page.switch)(session),
                locked,
                idle=_idle_reason(session, page),
            )
        )
    if page.special == TOGGLE_ADD:
        if not is_preset_curation_mode(session.settings.editor_mode):
            toggles.append(NavToggle(TOGGLE_ADD, True))
    if page.lock is not None:
        toggles.append(NavToggle(TOGGLE_LOCK, locked))
    return tuple(toggles)


def _root_children(session: TuningSession, root: NavPage) -> tuple[NavNode, ...]:
    """The rows for *root*'s fixed pages."""
    return tuple(
        NavNode(
            id=page.id,
            label=page.label,
            depth=1,
            parent_id=root.id,
            toggles=_page_row_toggles(session, root, page),
            dimmed=bool(_idle_reason(session, page)),
            tooltip=_idle_reason(session, page),
        )
        for page in root.children
    )


def _text_node(session: TuningSession, row: LayerRow, *, expandable: bool) -> NavNode:
    """The row of the text layer *row*: ``TXT 1: Chorus``, or how many clips one
    with no name holds, whose first words are its tooltip."""
    layer = find_text_layer(session.text, text_layer_id_of(row.key) or "")
    assert layer is not None
    tag = text_tag(session.text.text_layers.index(layer) + 1)
    return NavNode(
        id=row_node_id(row.key),
        label=tag,
        label_value=text_layer_detail(layer),
        tooltip="" if layer.name.strip() else first_words(layer),
        depth=1,
        parent_id="layers",
        expandable=expandable,
        row_key=row.key,
        toggles=(
            NavToggle(TOGGLE_ENABLED, row.enabled, row.locked),
            NavToggle(TOGGLE_LOCK, row.locked),
        ),
        draggable=True,
        drag_blocked=row.locked,
        handle_text=tag,
    )


def _idle_reason(session: TuningSession, page: NavPage) -> str:
    return "" if page.idle is None else page.idle(session)


def _layer_children(
    session: TuningSession,
    expanded: Collection[str],
    pages: bool,
    hidden: Collection[str],
    split_open: bool,
) -> tuple[NavNode, ...]:
    """A row for each layer, front to back, with the pages of each open one, and
    the Post-FX line and the split screen where they are among them. The
    visualizers in the split screen sit one level under its row."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return tuple(
            _layer_node(session, row, expandable=False)
            for row in _child_rows(session)
        )
    nodes: list[NavNode] = []
    rows = {row.key: row for row in layer_rows(session)}
    group = session.split_group or ()
    for key in listed_keys(session):
        if key == POST_FX_LINE:
            nodes.append(_line_node(session))
        elif key == SPLIT_SCREEN:
            nodes.append(_split_screen_node(session, split_open))
        elif key in rows and (split_open or key not in group):
            layer = _open_layer_nodes(session, rows[key], expanded, pages)
            if key in hidden:
                layer = (_marked_hidden(layer[0]), *layer[1:])
            if key in group:
                layer = tuple(
                    replace(node, depth=node.depth + 1, in_split=True)
                    for node in layer
                )
            nodes.extend(layer)
    return tuple(nodes)


def _open_layer_nodes(
    session: TuningSession,
    row: LayerRow,
    expanded: Collection[str],
    pages: bool,
) -> tuple[NavNode, ...]:
    """The layer's own row, then the pages under it while it is open."""
    if is_text_key(row.key):
        node = _text_node(session, row, expandable=pages)
        page_rows = text_page_nodes(row.key)
    else:
        node = _layer_node(session, row, expandable=pages)
        page_rows = layer_page_nodes(session, row.key)
    if node.expandable and node.id in expanded:
        return (node, *page_rows)
    if is_text_key(row.key):
        return (node,)
    return (replace(node, label_value=_effects_on_text(session, row.key)),)


def _split_screen_node(session: TuningSession, split_open: bool) -> NavNode:
    """The split screen's row. Folded, it has what the rows it hides would show."""
    group = session.split_group or ()
    if not group:
        value = EMPTY_SPLIT_HINT
    else:
        value = "" if split_open else split_count(len(group))
    return NavNode(
        id=SPLIT_SCREEN_ID,
        label=SPLIT_SCREEN_LABEL,
        label_value=value,
        expandable=bool(group),
        closed_marks=() if split_open else _closed_layer_marks(session, group),
        depth=1,
        parent_id="layers",
        is_split_screen=True,
        tooltip=split_screen_tooltip(session),
        draggable=bool(group),
        drag_blocked=session.layout.locked,
    )


def split_screen_tooltip(session: TuningSession) -> str:
    """Hover text for the split screen's row."""
    if not session.split_group:
        return "No visualizer is in the split screen, so they draw as they do without it"
    return (
        "The visualizers in the split screen share the frame in regions.\n"
        + (
            "Layers in front of it show over them, and it hides the ones behind it"
            if session.layout.split_solid
            else "Layers in front of it show over them, and the ones behind it show through"
        )
    )


def _line_node(session: TuningSession) -> NavNode:
    return NavNode(
        id=POST_FX_LINE_ID,
        label=POST_FX_LINE_LABEL,
        depth=1,
        parent_id="layers",
        is_line=True,
        dimmed=not session.post_fx.any_on,
        tooltip=post_fx_line_tooltip(session),
        draggable=True,
        drag_blocked=session.post_fx.locked,
    )


def post_fx_line_tooltip(session: TuningSession) -> str:
    """Hover text for the Post-FX line, in the navigator and on the strip."""
    lines = [
        "Post-FX and the Washout Guards apply to the layers below this line,",
        "and leave the ones above it alone",
    ]
    if not session.post_fx.any_on:
        lines.append("No Post-FX effect is on")
    return "\n".join(lines)


def _child_rows(session: TuningSession) -> tuple[LayerRow, ...]:
    rows = layer_rows(session)
    if is_preset_curation_mode(session.settings.editor_mode):
        focus = curation_focus_slot(session)
        return tuple(row for row in rows if row.key == focus)
    return rows


def named_visualizer_tooltip(layer: LayerRuntime) -> str:
    """What drives a visualizer whose own name does not say. Empty for one that
    goes by its stem."""
    return f"Driven by the {stem_phrase(layer.stem)}" if layer.name else ""


def _layer_node(session: TuningSession, row: LayerRow, *, expandable: bool) -> NavNode:
    """The row of the visualizer *row*."""
    slot = row.key
    layer = session.layers[slot]
    curation = is_preset_curation_mode(session.settings.editor_mode)
    return NavNode(
        id=layer_node_id(slot),
        label=row.name,
        tooltip=named_visualizer_tooltip(layer),
        depth=1,
        parent_id="layers",
        expandable=expandable,
        slot=slot,
        row_key=slot,
        toggles=(
            _curation_toggles(session, slot)
            if curation
            else _layer_toggles(session, slot)
        ),
        draggable=not curation,
        drag_blocked=row.locked,
        handle_text=""
        if curation
        else visualizer_tag(session.layer_z_order.index(slot) + 1),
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
    """Hover text for the icon that marks a placed layer, with split screen on (*split*) or off."""
    if split:
        where = "sits in its own box, not part of the split screen"
    else:
        where = "sits in its own box on the frame"
    return f"Placed visualizer: {where}. Click to open Placement"


BEHIND_SPLIT_TOOLTIP = (
    "Hidden by the split screen, which is in front of it.\n"
    "To show it, move it in front of the split screen, or give the split screen\n"
    "another blend mode or a lower opacity on the Mixer"
)


def _marked_hidden(node: NavNode) -> NavNode:
    """*node* with the mark of a layer the split screen hides, before its power."""
    at = [toggle.id for toggle in node.toggles].index(TOGGLE_ENABLED)
    mark = NavToggle(TOGGLE_HIDDEN, True, detail=BEHIND_SPLIT_TOOLTIP)
    return replace(node, toggles=(*node.toggles[:at], mark, *node.toggles[at:]))


def preset_preview_tooltip(owner: str) -> str:
    """Hover text for the pause icon while *owner* (such as "VIZ 1: Drums") previews."""
    return f"{owner} is previewing presets: click to resume preset switching."


def _layer_switch_detail(session: TuningSession, slot: str) -> str:
    """Why *slot*, though on, is out of sight: another layer is soloed."""
    solo = session.solo_slot
    if solo is None or solo == slot or not session.layers[slot].enabled:
        return ""
    return f"Hidden while {row_name(session, solo)} is soloed"


def _layer_toggles(session: TuningSession, slot: str) -> tuple[NavToggle, ...]:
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
        owner = row_name(session, slot)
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
            detail=_layer_switch_detail(session, slot),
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


def text_page_nodes(key: str) -> tuple[NavNode, ...]:
    """Page rows under the text layer *key* names, as the navigator shows them
    while it is open."""
    return tuple(
        NavNode(
            id=text_page_node_id(key, page.id),
            label=page.label,
            depth=2,
            parent_id=row_node_id(key),
        )
        for page in TEXT_PAGES
    )


@dataclass(frozen=True)
class PageTab:
    """One tab on the inspector title's icon line: a page in the open page's
    group, its short *label*, and whether it is the open page, or holds it. *compact*,
    when set, is a shorter label the title line falls back to, for every
    tab at once, when the labels do not fit. An empty one drops the tab.
    *on* marks a page whose own switch is on, and *note* says which way the
    switch is."""

    page_id: str
    label: str
    active: bool
    compact: str | None = None
    on: bool = False
    note: str = ""


def _switch_state(session: TuningSession, page: NavPage) -> tuple[bool, str]:
    """Whether *page*'s own switch is on and acting, and the words for it."""
    assert page.switch is not None
    idle = _idle_reason(session, page)
    if idle:
        return False, idle
    on = bool(attrgetter(page.switch)(session))
    return on, f"{page.label}: {'on' if on else 'off'}"


def page_tabs(session: TuningSession, node_id: str) -> tuple[PageTab, ...]:
    """Tabs for *node_id*'s root or layer and the pages under it, shown on
    that root or layer page and on every page under it.

    The first tab, Main, is the root or layer page itself. A root then lists its child pages the navigator shows. A visualizer lists its Milkdrop Preset
    page, its Preset List while preset switching is on, then its Effects and
    Placement pages. A text layer lists its Style, Placement, and Animation
    pages, and so does its clip page, whose Main is the clip. The open page's
    tab is active. Timeline strip rows, Settings, Project, and Presets pages, every page in preset
    curation, and Layers, whose page lists the layers itself, have none. A page
    with a switch of its own says on its tab whether it is on.
    """
    if is_preset_curation_mode(session.settings.editor_mode):
        return ()
    switches: dict[str, tuple[bool, str]] = {}
    slot = layer_slot_of(node_id)
    text_key = text_key_of(node_id)
    if slot is not None:
        if slot not in session.layers:
            return ()
        main_id = layer_node_id(slot)
        pages = tuple(
            (layer_page_node_id(slot, page.id), page.tab_label)
            for page in LAYER_PAGES
            if _layer_page_visible(session, slot, page.id)
        )
    elif text_key is not None:
        if find_text_layer(session.text, text_layer_id_of(text_key) or "") is None:
            return ()
        on_clip = is_text_clip_page(node_id)
        main_id = text_clip_node_id(text_key) if on_clip else row_node_id(text_key)
        page_node_id = text_clip_node_id if on_clip else text_page_node_id
        pages = tuple(
            (page_node_id(text_key, page.id), page.tab_label)
            for page in TEXT_PAGES
        )
    elif timeline_row_slot_of(node_id) is not None:
        return ()
    else:
        main_id = root_id(node_id)
        root = _ROOTS_BY_ID.get(main_id)
        pages = () if root is None else tuple(
            (page.id, page.tab_label) for page in root.children
        )
        if root is not None:
            switches = {
                page.id: _switch_state(session, page)
                for page in root.children
                if page.switch is not None
            }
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
                page_id == node_id,
                on=on,
                note=note,
            )
            for page_id, label in pages
            for on, note in (switches.get(page_id, (False, "")),)
        ),
    )
