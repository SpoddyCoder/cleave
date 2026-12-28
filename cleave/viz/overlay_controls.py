"""Render overlay row mutations for live tuning."""

from __future__ import annotations

from cleave.viz.edit_history import EditHistory
from cleave.viz.session import TuningSession
from cleave.viz.text_layer_controls import TextLayersControls


class OverlaysControls:
    """The overlay's lock and preview, and its text layers."""

    def __init__(
        self,
        session: TuningSession,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        text_layers: TextLayersControls | None = None,
    ) -> None:
        self.session = session
        self.text_layers = text_layers or TextLayersControls(
            session, duration_sec, history
        )

    def set_locked(self, locked: bool) -> None:
        overlays = self.session.overlays
        if overlays.locked == locked:
            return
        overlays.locked = locked

    def toggle_locked(self) -> None:
        overlays = self.session.overlays
        overlays.locked = not overlays.locked

    def enter_preview(self) -> None:
        if self.session.overlay_preview:
            return
        self.session.overlay_preview = True

    def exit_preview(self) -> None:
        if not self.session.overlay_preview:
            return
        self.session.overlay_preview = False
