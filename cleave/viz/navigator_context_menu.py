"""Right-click menu for a navigator row, and for the inspector tab of its page.

A root or layer row: expand or collapse it, and flip its on/off, solo, and
lock icons. The split screen's own row among the layers turns it on and off, and
can also move. The Layers row and every
layer have Add layer, with a submenu of the types. What else a layer has goes
by its type. A visualizer with more than one problem or notice leads with View all problems, then adds a page jump,
move up and down, and delete layer. A text layer adds Hold text on
screen, its page's buttons, and its rename, duplicate, move, and delete. A
sub-row (an effect, a layer page) lists the switches that
act for its page, naming the row that owns each when it is a parent, then
the page's own buttons; Preset List takes its page menu, and Song Markers
adds dropping a marker at the playhead. The right-click has already selected
the row, so its page shows in the inspector. Each item
calls the same path as its icon, button, or key, and a disabled item says why in its hint.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from cleave.layer_order import SPLIT_SCREEN
from cleave.viz.clip_presets import row_lock_reason, text_clips_lock_reason
from cleave.viz.commands import command_by_id, command_menu_item
from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
    ContextMenuProvider,
    ContextSubmenu,
    MenuIcon,
    join_groups,
)
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.inspector import page_command_ids
from cleave.viz.layer_row_menu import add_submenu, move_items, rename_item
from cleave.viz.layer_problems import is_problem, issue_menu_label, layer_issues
from cleave.viz.navigator import (
    LAYER_PAGE_PLACEMENT,
    LAYER_PAGE_PRESET_LIST,
    TEXT_PAGE_PLACEMENT,
    TOGGLE_ADD,
    TOGGLE_ENABLED,
    TOGGLE_LOCK,
    TOGGLE_SOLO,
    NavNode,
    NavToggle,
    ancestor_ids,
    build_navigator,
    layer_page_nodes,
    layer_page_of,
    page_toggles,
    shown_page_id,
    text_page_nodes,
    text_page_of,
)
from cleave.viz.preset_context_menu import preset_list_page_menu
from cleave.viz.row_hotkeys import activate_header_toggle, node_control_descriptor
from cleave.viz.take_waits import DELETE_LAYERS, EDIT_CLIPS, take_hint
from cleave.viz.text_layer_menu import text_layer_items

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

_TOGGLE_ITEMS: dict[str, tuple[str, str]] = {
    TOGGLE_ENABLED: ("Enabled", "E"),
    TOGGLE_SOLO: ("Solo", "S"),
    TOGGLE_LOCK: ("Locked", "L"),
}


def navigator_node_menu(
    controls: TuningControls,
    node_id: str,
    toggle_expanded: Callable[[str], None],
) -> ContextMenuProvider:
    """Provider for *node_id*'s menu; empty once the row is gone.

    *toggle_expanded* opens or closes a row as its twisty does.
    """

    def entries() -> tuple[ContextMenuEntry, ...]:
        return navigator_node_menu_entries(controls, node_id, toggle_expanded)

    return entries


def navigator_node_menu_entries(
    controls: TuningControls,
    node_id: str,
    toggle_expanded: Callable[[str], None],
) -> tuple[ContextMenuEntry, ...]:
    nodes = controls.navigator.rows()
    node = next((candidate for candidate in nodes if candidate.id == node_id), None)
    if node is None or node.is_line:
        return ()
    return _node_entries(controls, node, nodes, toggle_expanded)


def _node_entries(
    controls: TuningControls,
    node: NavNode,
    nodes: tuple[NavNode, ...],
    toggle_expanded: Callable[[str], None] | None,
) -> tuple[ContextMenuEntry, ...]:
    if node.is_split_screen:
        return join_groups(
            [
                _tree_items(controls, node, toggle_expanded),
                (split_screen_item(controls, "navigator.split_screen"),),
                # The first item is its on/off.
                _owner_switch_items(controls, node, nodes, leave_out=TOGGLE_ENABLED),
                move_items(controls.layer_rows, SPLIT_SCREEN, "navigator.split_screen"),
            ]
        )
    if _is_sub_row(node):
        return join_groups(
            [
                _tree_items(controls, node, toggle_expanded),
                _owner_switch_items(controls, node, nodes),
                _page_action_items(controls, node),
            ]
        )
    if node.is_text_row:
        return join_groups(
            [
                _tree_items(controls, node, toggle_expanded),
                (*_toggle_items(controls, node), _hold_text_item(controls)),
                (_add_clip_item(controls, node.row_key or ""),),
                text_layer_items(
                    controls.text_layers,
                    controls.layer_rows,
                    node.row_key,
                    "navigator.text",
                    above_delete=(_add_submenu(controls),),
                ),
            ]
        )
    layer_row = _is_visualizer_row(controls, node)
    groups: list[tuple[ContextMenuEntry, ...]] = [
        _issue_items(controls, node) if layer_row else (),
        _tree_items(controls, node, toggle_expanded),
        _toggle_items(controls, node),
    ]
    if layer_row:
        groups.append(_layer_items(controls, node))
    return join_groups(groups)


def layer_list_menu(controls: TuningControls, key: str) -> ContextMenuProvider:
    """The menu of a layer, or the split screen, in the Layers page's list: its
    navigator row's, but for opening and closing that row, which may not be in
    view."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        nodes = build_navigator(controls.session, {"layers"})
        node = next((node for node in nodes if node.drag_key == key), None)
        return () if node is None else _node_entries(controls, node, nodes, None)

    return entries


def page_tab_menu(controls: TuningControls, page_id: str) -> ContextMenuProvider:
    """The menu of a page's inspector tab: its navigator row's, but for opening
    and closing that row, which may not be listed."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        nodes = build_navigator(controls.session, ancestor_ids(page_id))
        node = next((node for node in nodes if node.id == page_id), None)
        return () if node is None else _node_entries(controls, node, nodes, None)

    return entries


def _is_sub_row(node: NavNode) -> bool:
    """A Post-FX effect, another root's child page, or a page under a layer."""
    return node.parent_id is not None and node.row_key is None


def _owner_switch_items(
    controls: TuningControls,
    node: NavNode,
    nodes: tuple[NavNode, ...],
    *,
    leave_out: str | None = None,
) -> tuple[ContextMenuEntry, ...]:
    """On/off, solo, and lock for the page, as its title line shows them.

    A switch a parent owns names that parent, as Locked (Post-FX), and acts
    through that parent's header, as the title line's button does.
    """
    items: list[ContextMenuEntry] = []
    for owned in page_toggles(controls.session, shown_page_id(node.id), nodes):
        toggle = owned.toggle
        label_key = _TOGGLE_ITEMS.get(toggle.id)
        descriptor = node_control_descriptor(owned.owner_id)
        if label_key is None or descriptor is None or toggle.id == leave_out:
            continue
        label, key = label_key
        if owned.owner_id != node.id:
            label = f"{label} ({owned.owner_label})"
        hint = navigator_toggle_hint(toggle)
        items.append(
            ContextMenuItem(
                id=f"navigator.toggle.{toggle.id}",
                label=label,
                run=lambda toggle_id=toggle.id, desc=descriptor: activate_header_toggle(
                    controls, toggle_id, desc
                ),
                enabled=hint is None,
                checked=toggle.active,
                shortcut=key,
                hint=hint,
            )
        )
    return tuple(items)


def _page_action_items(
    controls: TuningControls, node: NavNode
) -> tuple[ContextMenuEntry, ...]:
    """The page's buttons; Preset List takes its own page menu."""
    if node.slot is not None and layer_page_of(node.id) == LAYER_PAGE_PRESET_LIST:
        return preset_list_page_menu(controls, node.slot)()
    items: list[ContextMenuEntry] = []
    if node.id == "timeline.song_markers":
        items.append(_drop_marker_item(controls))
    if (
        layer_page_of(node.id) == LAYER_PAGE_PLACEMENT
        or text_page_of(node.id) == TEXT_PAGE_PLACEMENT
    ):
        items.extend(_placement_grid_items(controls))
    view = controls.build_view_state(paused=controls.playback.paused)
    items.extend(
        command_menu_item(
            command_by_id(command_id), controls, item_id=f"navigator.page.{command_id}"
        )
        for command_id in page_command_ids(view, node.id)
    )
    return tuple(items)


def _placement_grid_items(controls: TuningControls) -> tuple[ContextMenuItem, ...]:
    """Opens the page's placement grid, while the page's item has a box."""
    target = controls.placement.target()
    if target is None:
        return ()
    return (
        ContextMenuItem(
            id="navigator.placement_grid",
            label="Position on frame…",
            run=controls.open_placement_grid,
            enabled=not target.locked,
            hint=target.lock_reason,
        ),
    )


def _drop_marker_item(controls: TuningControls) -> ContextMenuItem:
    hint = take_hint(controls.session, "drop markers")
    return ContextMenuItem(
        id="navigator.drop_marker",
        label="Drop song marker at playhead",
        run=controls.song_markers.drop,
        enabled=hint is None,
        shortcut="Ctrl+Enter",
        hint=hint,
    )


def _issue_items(
    controls: TuningControls, node: NavNode
) -> tuple[ContextMenuEntry, ...]:
    """View all problems, while the layer has more than one problem or notice."""
    slot = node.slot
    assert slot is not None
    issues = layer_issues(controls.session, slot)
    if issues.count < 2:
        return ()
    return (
        ContextSubmenu(
            id="navigator.issues",
            label="View all problems",
            items=tuple(
                ContextMenuItem(
                    id=f"navigator.issue.{index}",
                    label=issue_menu_label(issue),
                    run=lambda index=index: controls.show_issue(slot, index),
                    icon=MenuIcon.PROBLEM if is_problem(issue) else MenuIcon.NOTICE,
                )
                for index, issue in enumerate(issues.items())
            ),
        ),
    )


def _tree_items(
    controls: TuningControls,
    node: NavNode,
    toggle_expanded: Callable[[str], None] | None,
) -> tuple[ContextMenuEntry, ...]:
    items: list[ContextMenuEntry] = []
    if node.expandable and toggle_expanded is not None:
        expanded = controls.shell_focus.is_open(node.id)
        items.append(
            ContextMenuItem(
                id="navigator.expand",
                label="Collapse" if expanded else "Expand",
                run=lambda: toggle_expanded(node.id),
                shortcut="Left" if expanded else "Right",
            )
        )
    pages: tuple[NavNode, ...] = ()
    if node.is_text_row and node.row_key is not None:
        pages = text_page_nodes(node.row_key)
    elif node.slot is not None and _is_visualizer_row(controls, node):
        pages = layer_page_nodes(controls.session, node.slot)
    if pages:
        items.append(
            ContextSubmenu(
                id="navigator.go_to",
                label="Go to page",
                items=tuple(_go_to_item(controls, page) for page in pages),
            )
        )
    return tuple(items)


def _go_to_item(controls: TuningControls, page: NavNode) -> ContextMenuItem:
    def run() -> None:
        controls.navigator.select(page.id)
        controls.navigator.activate()

    return ContextMenuItem(id=f"navigator.go_to.{page.id}", label=page.label, run=run)


def _toggle_items(
    controls: TuningControls, node: NavNode
) -> tuple[ContextMenuEntry, ...]:
    descriptor = node_control_descriptor(node.id)
    items: list[ContextMenuEntry] = []
    for toggle in node.toggles:
        if toggle.id == TOGGLE_ADD:
            items.append(_add_submenu(controls))
            continue
        label_key = _TOGGLE_ITEMS.get(toggle.id)
        if label_key is None or descriptor is None:
            continue
        label, key = label_key
        hint = navigator_toggle_hint(toggle)
        items.append(
            ContextMenuItem(
                id=f"navigator.toggle.{toggle.id}",
                label=label,
                run=lambda toggle_id=toggle.id: activate_header_toggle(
                    controls, toggle_id, descriptor
                ),
                enabled=hint is None,
                checked=toggle.active,
                shortcut=key,
                hint=hint,
            )
        )
    return tuple(items)


def split_screen_item(controls: TuningControls, item_id: str) -> ContextMenuItem:
    """Split screen, ticked while it is on, as the Split Screen page's switch."""
    layout = controls.session.layout
    hint = _LOCKED_HINT if layout.locked else None
    return ContextMenuItem(
        id=item_id,
        label="Split screen",
        run=lambda: controls.layout.set_mode("stack" if layout.split else "split"),
        enabled=hint is None,
        checked=layout.split,
        hint=hint,
    )


_LOCKED_HINT = "Locked: unlock to change"


def navigator_toggle_hint(toggle: NavToggle) -> str | None:
    return _LOCKED_HINT if toggle.blocked else toggle.idle or None


def _add_submenu(controls: TuningControls) -> ContextSubmenu:
    return add_submenu(controls.layer_rows, "navigator.add")


def _hold_text_item(controls: TuningControls) -> ContextMenuItem:
    return replace(
        command_menu_item(
            command_by_id("view.hold_text"),
            controls,
            item_id="navigator.text.hold",
            disabled_hint="No text layer is on",
        ),
        shortcut="V",
    )


def _add_clip_item(controls: TuningControls, key: str) -> ContextMenuItem:
    """Add clip, for the text layer *key* names, whichever page is open."""
    session = controls.session
    hint = take_hint(session, EDIT_CLIPS) or text_clips_lock_reason(session, (key,))
    return ContextMenuItem(
        id="navigator.page.text_layer.add_clip",
        label="Add clip\u2026",
        run=lambda: controls.add_text_clip(key),
        enabled=hint is None,
        hint=hint,
    )


def _is_visualizer_row(controls: TuningControls, node: NavNode) -> bool:
    return (
        node.is_visualizer_row
        and not is_preset_curation_mode(controls.session.settings.editor_mode)
    )


def _layer_items(
    controls: TuningControls, node: NavNode
) -> tuple[ContextMenuEntry, ...]:
    slot = node.slot
    assert slot is not None
    session = controls.session
    lifecycle = controls.layer_lifecycle
    delete_hint = take_hint(session, DELETE_LAYERS) or row_lock_reason(
        session, slot, "delete it"
    )

    can_remove = lifecycle.can_remove()
    return (
        rename_item(
            session, slot, lambda: lifecycle.prompt_rename(slot), "navigator.layer"
        ),
        *move_items(controls.layer_rows, slot, "navigator.layer"),
        CONTEXT_SEPARATOR,
        _add_submenu(controls),
        ContextMenuItem(
            id="navigator.layer.delete",
            label="Delete visualizer…",
            run=lambda: lifecycle.prompt_delete(slot),
            enabled=can_remove and delete_hint is None,
            shortcut="Delete",
            hint=delete_hint
            or (None if can_remove else "Must have at least 1 visualizer"),
        ),
    )
