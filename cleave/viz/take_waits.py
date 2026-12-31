"""What waits until a take stops, and the one way to say so.

A take owns the clips of the armed rows and the numbers of the layers, so edits
that would change either are refused while it runs. Keys, buttons, and menu items
all give the same reason: "Stop recording to undo".
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cleave.viz.session import TuningSession

EDIT_CLIPS = "edit clips"
SELECT_CLIPS = "select clips"
FILL_ROWS = "fill or clear rows"
CHANGE_PRESETS = "change presets"
SOLO_LAYER = "solo a visualizer"
ADD_VISUALIZER = "add a visualizer"
DELETE_LAYERS = "delete visualizers"
REORDER_LAYERS = "reorder visualizers"
MOVE_POST_FX_LINE = "move the Post-FX line"
MOVE_SPLIT_SCREEN = "move the split screen"
SWITCH_SPLIT_SCREEN = "turn split screen on or off"
PLACE_VISUALIZER = "change whether it is placed"


def wait_text(verb: str) -> str:
    """Why *verb* cannot happen during a take."""
    return f"Stop recording to {verb}"


def take_hint(session: TuningSession, verb: str) -> str | None:
    """``wait_text`` while a take runs, or None when *verb* can go ahead."""
    return wait_text(verb) if session.timeline.recording else None


def waits_for_take(
    session: TuningSession, verb: str, notify: Callable[[str], None] | None
) -> bool:
    """Whether a take keeps *verb* waiting. Says so when it does."""
    hint = take_hint(session, verb)
    if hint is not None and notify is not None:
        notify(hint)
    return hint is not None
