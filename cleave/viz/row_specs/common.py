"""Shared row-spec helpers used by more than one domain module."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, TypeVar

from cleave.choice import choice_index
from cleave.config_schema.descriptors import parse_hex_colour, rgb_to_hex
from cleave.song_length import SongLengthUnit, song_length_steps
from cleave.viz.colour_parse import (
    parse_hex_colour_or_none,
    validate_hex_colour,
    validate_optional_hex_colour,
)
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.on_screen import OnScreen
from cleave.viz.row_kinds import RowAffordance, RowDescriptor
from cleave.viz.row_spec import (
    ChoiceJump,
    ColourTargetFn,
    RowChoice,
    RowPresentStyle,
    RowSpec,
)
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

T = TypeVar("T")


def on_off_text(value: bool) -> str:
    return "on" if value else "off"


def lock_text(locked: bool) -> str:
    return "locked" if locked else "unlocked"


def on_screen_row_spec(
    value: Callable[[TuningViewState, RowDescriptor], OnScreen],
    *,
    parent_group: str | None = None,
) -> RowSpec:
    """The on screen now line of a layer's page, or of its row's."""
    return RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="on screen now",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, desc: value(state, desc).text,
        parent_group=parent_group,
        navigable=False,
    )


def _open_post_fx(controls: TuningControls, _desc: RowDescriptor) -> None:
    controls.navigator.select("post_fx")
    controls.navigator.activate()


def _post_fx_side(state: TuningViewState, desc: RowDescriptor) -> str:
    skipped = (desc.text_layer or desc.slot) in state.above_post_fx
    return "skipped (above the line)" if skipped else "applies"


def post_fx_side_row_spec(*, parent_group: str) -> RowSpec:
    """Which side of the Post-FX line a layer is on, on its own page."""
    return RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="post-fx",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_post_fx_side,
        apply_action=_open_post_fx,
        activate_on_double_click=True,
        help_title="Post-FX",
        help_entries=(("Enter", "open Post-FX"),),
        help_description=(
            "Whether Post-FX and the Washout Guards change this layer. They apply to the layers below the Post-FX line in the navigator, and skip the ones above it. Drag the layer across the line, or right-click it, to change sides.",
            "The visualizers in the split screen are all on the same side of the line. Moving one of them across it alone takes it out of the split screen.",
        ),
        parent_group=parent_group,
    )


# For the help of each Post-FX page.
POST_FX_LINE_HELP = (
    "It changes only the layers below the Post-FX line in the navigator. Drag the line, or a layer across it, to choose which."
)


# For the split screen's row, on the Layers page and in the navigator.
SPLIT_SCREEN_ROW_HELP = (
    "The visualizers indented under this row are in the split screen: each fills its own region of the frame. Every other layer draws as it does without split screen, in front of the regions if it is above this row, and behind them if it is below the indented ones.",
    "The arrow folds the split screen down to this row. Drag the row, folded or not, to move the split screen, with its visualizers, past the other layers or across the Post-FX line. It hides whatever is behind it until you change its blend mode or opacity on its card on the Mixer.",
    "Drag a visualizer in or out, or right-click it and choose Move into split screen or Move out of split screen. Text and placed visualizers cannot be in it, and nothing can be dragged into it while it is folded.",
)


def noop_horizontal(
    _controls: TuningControls,
    _desc: RowDescriptor,
    _forward: bool,
    _large: bool,
) -> None:
    return


CLIP_EDGE_HELP_ENTRIES = (
    ("Left/Right", "move by one snap step, faster the longer you hold"),
    ("PgUp/PgDn", "move by one bar"),
)


def clip_step_time(controls: TuningControls, t_sec: float, forward: bool) -> float:
    """One Placement Snap step from *t_sec*, for rows that set
    when a clip comes on or goes."""
    return controls.clip_editor.step_time(t_sec, forward=forward, large=False)


def bool_choice(
    value: Callable[[TuningViewState, RowDescriptor], bool],
    display: Callable[[bool], str] = on_off_text,
) -> RowChoice:
    """Two options, false then true, so Right turns the value on."""
    return RowChoice(
        labels=lambda: (display(False), display(True)),
        index=lambda state, desc: int(bool(value(state, desc))),
    )


def options_choice(
    options: Callable[[], Sequence[T]] | Sequence[T],
    value: Callable[[TuningViewState, RowDescriptor], T],
    display: Callable[[T], str] = str,
    *,
    jump: ChoiceJump | None = None,
    combo: bool = False,
    mixed: Callable[[TuningViewState, RowDescriptor], bool] = lambda _s, _d: False,
) -> RowChoice:
    """One of ``options`` (a sequence, or a function for a list found at run time)."""

    def resolved() -> Sequence[T]:
        return options() if callable(options) else options

    return RowChoice(
        labels=lambda: tuple(display(o) for o in resolved()),
        index=lambda state, desc: choice_index(resolved(), value(state, desc)),
        jump=jump,
        combo=combo,
        mixed=mixed,
    )


def colour_edit_action(
    colour_target: ColourTargetFn,
) -> Callable[[TuningControls, RowDescriptor], None]:
    """Edit the hex text inline. The swatch opens the picker."""

    def action(controls: TuningControls, desc: RowDescriptor) -> None:
        target = colour_target(controls, desc)

        def on_commit(draft: str) -> None:
            if target.optional:
                target.apply(parse_hex_colour_or_none(draft))
            else:
                target.apply(parse_hex_colour(draft, "colour"))
            target.done()

        controls.inline_edit.begin_text(
            desc,
            "" if target.current is None else rgb_to_hex(target.current),
            on_commit,
            validate=(
                validate_optional_hex_colour
                if target.optional
                else validate_hex_colour
            ),
            mixed=target.mixed(),
        )

    return action


def song_length_entry(
    *,
    read: Callable[[TuningControls], float],
    write: Callable[[TuningControls, float], None],
    unit: Callable[[TuningControls], SongLengthUnit],
    max_seconds: float,
) -> NumericEntry:
    """A length typed in the unit it is counted in: beats, bars, or seconds."""

    def unit_text(controls: TuningControls, _desc: RowDescriptor) -> str:
        current = unit(controls)
        return "s" if current == "seconds" else current

    return NumericEntry(
        read=lambda c, _d: read(c),
        write=lambda c, _d, value: write(c, value),
        minimum=0.0,
        maximum=max_seconds,
        decimals=2,
        allowed=lambda c, _d: song_length_steps(unit(c)),
        unit_for=unit_text,
    )
