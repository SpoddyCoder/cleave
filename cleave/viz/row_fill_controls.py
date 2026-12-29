"""Filling layer rows with clips: from the stem, for the whole song, or none.

**Follow stem**, **Fill whole song**, and **Clear row** act on one row, from its
header button, its menu, and its page. **Fill all rows** does the same for every
layer from one dialog. Each is one undo step, keeps whether every layer is on,
and leaves text alone. A row's own clips are never replaced without asking,
unless what replaces them is the same. Fill whole song and Clear row ask about a
stem's clips too.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from cleave.stems import stem_control_label, stem_phrase
from cleave.timeline import (
    TimelineLane,
    deal_lane_presets,
    empty_lane,
    lane_clips,
    whole_song_lane,
)
from cleave.viz.clip_presets import (
    TIMELINE_LOCK_REASON,
    clips_lock_reason,
    is_each_clip,
    own_clips_message,
)
from cleave.viz.edit_history import EditHistory
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost
from cleave.viz.row_lanes import follow_again, give_own_clips, row_lane, stem_lane
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import row_name
from cleave.viz.take_waits import FILL_ROWS, take_hint
from cleave.viz.timeline_clip_edits import prune_clip_selection

RowFill = Literal["stems", "whole song", "nothing"]
ROW_FILLS: tuple[RowFill, ...] = ("stems", "whole song", "nothing")

_FILL_ALL_HELP = (
    "Gives every visualizer's row the same kind of clips, in one step. Text layers are left alone, and a visualizer that is off stays off.",
)
_FILL_HELP = ("What every visualizer's row is filled with.",)
_FILL_OPTION_HELP = (
    "every visualizer follows its stem: Cleave places clips where the stem plays, and keeps them up to date.",
    "one clip on every row, so each visualizer plays throughout.",
    "every row is left empty, to add clips by hand or record them.",
)


@dataclass(frozen=True)
class RowFillState:
    """What a row's fill buttons and menu items show.

    ``refusal`` says why its clips cannot change now, or None when they can.
    """

    follows: bool
    has_clips: bool
    follow_asks: bool
    whole_song_asks: bool
    refusal: str | None


def follow_label(state: RowFillState | None) -> str:
    """The page's Follow stem button."""
    if state is None:
        return "Follow stem"
    if state.follows:
        return "Keep as my own"
    return "Follow stem…" if state.follow_asks else "Follow stem"


def whole_song_label(state: RowFillState | None) -> str:
    asks = state is not None and state.whole_song_asks
    return "Fill whole song…" if asks else "Fill whole song"


def row_clips_text(session: TuningSession, slot: str, duration_sec: float) -> str:
    """How many clips *slot*'s row has, and where they come from."""
    count = len(lane_clips(row_lane(session, slot), duration_sec=duration_sec))
    number = str(count) if count else "none"
    layer = session.layers[slot]
    if not layer.follow_stem:
        return f"{number}, your own" if count else number
    if session.signals is None:
        return f"{number}, as the song has no analysis"
    return f"{number}, from the {stem_phrase(layer.stem)}"


def _clips(count: int) -> str:
    return "1 clip" if count == 1 else f"{count} clips"


class RowFillController:
    """Asks for and applies what fills the layers' rows."""

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        history: EditHistory,
        *,
        duration_sec: float,
        on_notification: Callable[[str], None] | None = None,
        on_rows_change: Callable[[], None] | None = None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._history = history
        self._duration_sec = duration_sec
        self._on_notification = on_notification
        self._on_rows_change = on_rows_change
        # The last fill confirmed in the Fill all rows dialog, for this session.
        self._last_fill = 0

    # --- one row

    def state(self, slot: str) -> RowFillState:
        layer = self.session.layers[slot]
        return RowFillState(
            follows=layer.follow_stem,
            has_clips=bool(self._row_clips(slot)),
            follow_asks=self._lost_clips(slot, "stems") > 0,
            whole_song_asks=self._replaced_clips(slot, "whole song") > 0,
            refusal=self.refusal((slot,)),
        )

    def refusal(self, slots: Sequence[str]) -> str | None:
        """Why the clips on *slots* cannot be filled now, or None when they can."""
        waits = take_hint(self.session, FILL_ROWS)
        if waits is not None:
            return waits
        if self.session.timeline.locked:
            return TIMELINE_LOCK_REASON
        return clips_lock_reason(self.session, slots)

    def toggle_follow(self, slot: str) -> None:
        """Follow the stem, asking before the row's own clips go. On a row that
        follows, keep the clips as the user's own."""
        if self._refused((slot,)):
            return
        if self.session.layers[slot].follow_stem:
            self._keep_as_own(slot)
            return
        stem = stem_control_label(self.session.layers[slot].stem)
        self._ask_then_fill(
            slot,
            self._lost_clips(slot, "stems"),
            "stems",
            "Follow stem",
            f"Cleave places the row's clips from the {stem} stem instead."
            if stem != "full-mix"
            else "The full mix gives the row one clip for the whole song instead.",
        )

    def prompt_whole_song(self, slot: str) -> None:
        """Give the row one clip for the whole song, asking before any other clips
        go, a stem's included."""
        if not self._refused((slot,)):
            self._ask_then_fill(
                slot,
                self._replaced_clips(slot, "whole song"),
                "whole song",
                "Fill whole song",
                "The row stops following its stem and gets one clip for the whole song instead."
                if self.session.layers[slot].follow_stem
                else "The row gets one clip for the whole song instead.",
            )

    def prompt_clear(self, slot: str) -> None:
        """Ask, then remove every clip on the row."""
        if self._refused((slot,)):
            return
        name = row_name(self.session, slot)
        count = len(self._row_clips(slot))
        if not count:
            self._notify(f"{name} has no clips to clear")
            return
        self._modal.prompt_confirm(
            f"Clear {_clips(count)} from {name}?",
            "Clear row",
            lambda: self._fill((slot,), "nothing", "Clear row"),
            body="The row stops following its stem and stays empty."
            if self.session.layers[slot].follow_stem
            else None,
            destructive=True,
        )

    def _ask_then_fill(
        self, slot: str, replaced: int, fill: RowFill, verb: str, body: str
    ) -> None:
        """Fill the row, asking first when *replaced* clips would go."""
        if not replaced:
            self._fill((slot,), fill, verb)
            return
        self._modal.prompt_confirm(
            f"Replace {_clips(replaced)} on {row_name(self.session, slot)}?",
            verb,
            lambda: self._fill((slot,), fill, verb),
            body=body,
            destructive=True,
        )

    def _keep_as_own(self, slot: str) -> None:
        with self._history.recording("Keep clips as my own") as edit:
            give_own_clips(self.session, slot, row_lane(self.session, slot))
        if edit.refused is None:
            self._rows_changed()
            self._notify(own_clips_message(self.session, (slot,)))

    # --- every row

    def prompt_fill_all(self) -> None:
        """Ask what to fill every layer's row with."""
        slots = tuple(self.session.layer_z_order)
        if self._refused(slots):
            return
        self._modal.prompt_form(
            FormSpec(
                title="Fill all rows",
                fields=(
                    FormField(
                        "fill",
                        "fill with",
                        ROW_FILLS,
                        self._last_fill,
                        help=_FILL_HELP,
                        option_help=_FILL_OPTION_HELP,
                    ),
                ),
                confirm_label="Fill all rows",
                on_confirm=self._confirm_fill_all,
                info=self._fill_all_info,
                destructive=any(
                    self._row_clips(slot)
                    for slot in slots
                    if not self.session.layers[slot].follow_stem
                ),
                help=_FILL_ALL_HELP,
            )
        )

    def _fill_all_info(self, values: FormValues) -> str:
        fill = ROW_FILLS[values["fill"]]
        lost = sum(self._lost_clips(slot, fill) for slot in self.session.layer_z_order)
        verb = "Removes" if fill == "nothing" else "Replaces"
        return f"{verb} {lost or 'none'} of your own clips"

    def _confirm_fill_all(self, values: FormValues) -> None:
        self._last_fill = values["fill"]
        self._fill(
            tuple(self.session.layer_z_order), ROW_FILLS[values["fill"]], "Fill all rows"
        )

    # --- both

    def _row_clips(self, slot: str, lane: TimelineLane | None = None) -> list:
        return lane_clips(
            row_lane(self.session, slot) if lane is None else lane,
            duration_sec=self._duration_sec,
        )

    def _filled_lane(self, slot: str, fill: RowFill) -> TimelineLane:
        """What *fill* puts on the row, with the preset list dealt onto it."""
        if fill == "stems":
            return stem_lane(self.session, slot)
        if fill == "nothing":
            return empty_lane()
        lane = whole_song_lane()
        if is_each_clip(self.session, slot):
            return deal_lane_presets(lane, self.session.layers[slot].preset_list)
        return lane

    def _lost_clips(self, slot: str, fill: RowFill) -> int:
        """How many of the user's own clips *fill* would replace on the row."""
        if self.session.layers[slot].follow_stem:
            return 0
        return self._replaced_clips(slot, fill)

    def _replaced_clips(self, slot: str, fill: RowFill) -> int:
        """How many clips *fill* would replace on the row, whoever placed them.
        None when it leaves the same ones."""
        clips = self._row_clips(slot)
        if clips == self._row_clips(slot, self._filled_lane(slot, fill)):
            return 0
        return len(clips)

    def _fill(self, slots: tuple[str, ...], fill: RowFill, label: str) -> None:
        if self._refused(slots):
            return
        session = self.session
        lanes: Mapping[str, TimelineLane] = {
            slot: self._filled_lane(slot, fill) for slot in slots
        }
        with self._history.recording(label, keeps_list_order=True) as edit:
            for slot, lane in lanes.items():
                if fill == "stems":
                    follow_again(session, slot)
                else:
                    give_own_clips(session, slot, lane)
        if edit.refused is not None:
            return
        if set(slots) & set(session.timeline.clip_selection.slots()):
            prune_clip_selection(session, self._duration_sec)
        self._rows_changed()
        self._notify(self._filled_message(slots, fill, all_rows=label == "Fill all rows"))

    def _filled_message(
        self, slots: tuple[str, ...], fill: RowFill, *, all_rows: bool
    ) -> str:
        subject = "Every visualizer" if all_rows else row_name(self.session, slots[0])
        message = {
            "stems": f"{subject} now follows its stem",
            "whole song": f"{subject} now has one clip for the whole song",
            "nothing": f"{subject} now has no clips",
        }[fill]
        off = sum(1 for slot in slots if not self.session.layers[slot].enabled)
        if not off or fill == "nothing":
            return message
        if not all_rows:
            return f"{message}, but is still off"
        return f"{message}; {off} {'visualizer' if off == 1 else 'visualizers'} still off"

    def _refused(self, slots: Sequence[str]) -> bool:
        reason = self.refusal(slots)
        if reason is not None:
            self._notify(reason)
        return reason is not None

    def _rows_changed(self) -> None:
        if self._on_rows_change is not None:
            self._on_rows_change()

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
