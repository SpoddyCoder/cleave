"""Right-click menu for the preview (the visualiser rect).

Play or pause, solo a layer, pick stack or split for the Layout, pick the
preview quality, grab a still, Play full screen, and Full screen editor. The
solo items read the navigator's own icons and the Layout items its menu, so
their checks, locks, and hints match it; each item calls the same path as its
icon or key.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

from cleave.viz.commands import (
    PREVIEW_QUALITY_COMMANDS,
    command_by_id,
    command_menu_item,
)
from cleave.viz.context_menu import (
    ContextMenuEntry,
    ContextMenuItem,
    ContextMenuLeaf,
    ContextMenuProvider,
    ContextSubmenu,
    join_groups,
)
from cleave.viz.navigator import (
    TOGGLE_SOLO,
    NavNode,
    NavToggle,
    build_navigator,
)
from cleave.viz.navigator_context_menu import layout_mode_items
from cleave.viz.row_hotkeys import activate_header_toggle, node_control_descriptor
from cleave.viz.take_waits import SOLO_LAYER, take_hint

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls



class PreviewTransport(Protocol):
    @property
    def paused(self) -> bool: ...

    def toggle_transport(self) -> None: ...


def preview_menu(
    controls: TuningControls, transport: PreviewTransport
) -> ContextMenuProvider:
    def entries() -> tuple[ContextMenuEntry, ...]:
        return preview_menu_entries(controls, transport)

    return entries


def preview_menu_entries(
    controls: TuningControls, transport: PreviewTransport
) -> tuple[ContextMenuEntry, ...]:
    # Layers open, so the visualizers' rows (and their solo icons) are listed.
    nodes = build_navigator(controls.session, {"layers"})
    return join_groups(
        [
            (_transport_item(transport),),
            _view_items(controls, nodes),
            (_quality_submenu(controls), _still_item(controls)),
            (
                command_menu_item(command_by_id("view.play_fullscreen"), controls),
                command_menu_item(command_by_id("view.fullscreen_editor"), controls),
            ),
        ]
    )


def play_fullscreen_menu(
    controls: TuningControls, transport: PreviewTransport
) -> ContextMenuProvider:
    """Right-click menu while Play full screen shows only the visualiser."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        return (
            _transport_item(transport),
            ContextMenuItem(
                id="play_fullscreen.exit",
                label="Exit full screen",
                run=lambda: controls.window.request_play_fullscreen(False),
                shortcut="Esc",
            ),
        )

    return entries


def _transport_item(transport: PreviewTransport) -> ContextMenuItem:
    return ContextMenuItem(
        id="preview.transport",
        label="Play" if transport.paused else "Pause",
        run=transport.toggle_transport,
        shortcut="Space",
    )


def _view_items(
    controls: TuningControls, nodes: tuple[NavNode, ...]
) -> tuple[ContextMenuEntry, ...]:
    items: list[ContextMenuEntry] = []
    solo = _solo_submenu(controls, nodes)
    if solo is not None:
        items.append(solo)
    if any(node.id == "layout" for node in nodes):
        items.append(
            ContextSubmenu(
                id="preview.layout",
                label="Layout",
                items=layout_mode_items(controls, "preview.layout"),
            )
        )
    return tuple(items)


def _solo_submenu(
    controls: TuningControls, nodes: tuple[NavNode, ...]
) -> ContextSubmenu | None:
    layers = [
        (node, toggle)
        for node in nodes
        if node.is_visualizer_row
        and (toggle := _toggle(node, TOGGLE_SOLO)) is not None
    ]
    if not layers:
        return None
    session = controls.session
    current = session.solo_slot
    hint = take_hint(session, SOLO_LAYER)

    def clear() -> None:
        if current is not None:
            controls.layer_mutations.exit_solo(current)

    children: list[ContextMenuLeaf] = [
        ContextMenuItem(
            id="preview.solo.none",
            label="None",
            run=clear,
            checked=current is None,
        )
    ]
    children.extend(
        ContextMenuItem(
            id=f"preview.solo.{node.slot}",
            label=node.label,
            run=_toggle_run(controls, node, TOGGLE_SOLO),
            enabled=hint is None,
            checked=toggle.active,
            hint=hint,
        )
        for node, toggle in layers
    )
    return ContextSubmenu(
        id="preview.solo",
        label="Solo visualizer",
        items=tuple(children),
        enabled=hint is None,
        hint=hint,
    )


def _quality_submenu(controls: TuningControls) -> ContextSubmenu:
    """View > Preview quality, as a submenu."""
    return ContextSubmenu(
        id="preview.quality",
        label="Preview quality",
        items=tuple(
            command_menu_item(command, controls) for command in PREVIEW_QUALITY_COMMANDS
        ),
    )


def _still_item(controls: TuningControls) -> ContextMenuItem:
    capture = controls.still_capture
    hint: str | None = None
    if not capture.available:
        hint = "No project folder to save into"
    elif capture.busy:
        hint = "Capturing a still"
    elif controls.project_render.busy:
        hint = "Render in progress"
    return ContextMenuItem(
        id="preview.grab_still",
        label="Grab still",
        run=capture.request,
        enabled=hint is None,
        hint=hint,
    )


def _toggle(node: NavNode, toggle_id: str) -> NavToggle | None:
    return next((toggle for toggle in node.toggles if toggle.id == toggle_id), None)


def _toggle_run(
    controls: TuningControls, node: NavNode, toggle_id: str
) -> Callable[[], None]:
    descriptor = node_control_descriptor(node.id)

    def run() -> None:
        if descriptor is not None:
            activate_header_toggle(controls, toggle_id, descriptor)

    return run
