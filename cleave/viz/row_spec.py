"""Unified panel row spec for the live tuning overlay.

``RowSpec`` is the single registry entry per ``RowKind``: affordance, help,
navigation, labels, present style, and Left/Right mutations. Placement stays
in row_sections.py. Identity types live in row_kinds.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import TYPE_CHECKING

from cleave.choice import ChoiceKind, choice_kind
from cleave.effects.registry import effect_label
from cleave.layer_order import text_layer_id_of
from cleave.preset_library import BlacklistReason
from cleave.viz.inline_edit import ColourTarget
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_sections import (
    MIXER_SECTION_KINDS,
    POST_FX_SECTION_KINDS,
    SPLIT_SCREEN_KINDS,
    TEXT_CLIP_EDIT_KINDS,
    TEXT_LAYER_SECTION_KINDS,
    TIMELINE_SECTION_KINDS,
)
from cleave.viz.strip_rows import row_locked
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


class RowPresentStyle(Enum):
    LABELED_VALUE = auto()
    HEADING = auto()
    # A subheading with its value right-aligned in the value colour, where a
    # row's value sits (Presets > Library counts).
    HEADING_VALUE = auto()
    PATH_ICON = auto()
    FULL_LINE = auto()
    DYNAMIC = auto()
    # A list entry: label, then the choice right after it, then the nav
    # buttons at the row's right edge.
    LIST_ITEM = auto()
    # A Mixer card: two lines, its own controls (shell_inspector_mixer).
    MIXER_CHANNEL = auto()
    # A layer, or the Post-FX line, in the Layers page's list (shell_inspector_layers).
    LAYER_ITEM = auto()
    # A line about the page, after the amber notice icon, on as many lines as it
    # needs. No stop for the keys.
    NOTICE = auto()


class FitStrategy(Enum):
    PLAIN = auto()
    PATH = auto()
    NONE = auto()


FieldMutator = Callable[["TuningControls", RowDescriptor, bool, bool], None]
# (controls, time in seconds, forward) -> the time one step on.
StepTimeFn = Callable[["TuningControls", float, bool], float]
ActionMutator = Callable[["TuningControls", RowDescriptor], None]
ColourTargetFn = Callable[["TuningControls", RowDescriptor], ColourTarget]
VisibilityIconFn = Callable[[TuningViewState, RowDescriptor], tuple[bool, bool]]
ChoiceJump = Callable[["TuningControls", RowDescriptor, int], None]


@dataclass(frozen=True)
class RowChoice:
    """A row whose value is one of a fixed list of options.

    ``labels`` are the options as shown, in order; ``index`` is the current one.
    Up to three options draw as segments, more as a combo (``choice_kind``).
    ``combo`` draws a combo whatever the count, for options too long to sit
    side by side.
    ``jump`` moves by any number of options in one change. Without it, a pick
    steps through ``apply_horizontal`` one option at a time, which suits rows
    with few options and no costly side effect.
    """

    labels: Callable[[], tuple[str, ...]]
    index: Callable[[TuningViewState, RowDescriptor], int]
    jump: ChoiceJump | None = None
    combo: bool = False
    # Whether several things the row sets differ. ``index`` is then the one
    # steps start from, no option draws as chosen, and picking any sets all.
    mixed: Callable[[TuningViewState, RowDescriptor], bool] = lambda _s, _d: False

    def kind(self) -> ChoiceKind:
        return choice_kind(len(self.labels()), combo=self.combo)


def row_choice_kind(kind: RowKind) -> ChoiceKind | None:
    """Segments or combo for a choice row; None for any other row."""
    choice = ROW_SPECS[kind].choice
    return None if choice is None else choice.kind()


@dataclass(frozen=True)
class RowNavButton:
    """Icon button after a row label, or at the right edge of a list item.

    Dims when *available* is false. *tooltip* names what a press does.
    """

    glyph: str
    available: Callable[[TuningViewState, RowDescriptor], bool]
    action: ActionMutator
    tooltip: Callable[[TuningViewState, RowDescriptor], str] | None = None


@dataclass(frozen=True)
class SplitHelp:
    """A row's help with split screen on, for a row whose stack-only
    controls (blend mode, opacity, the limiter) leave it then.

    Each field replaces its ``help_*`` namesake on the ``RowSpec``; None and
    empty mean none. *numeric* False drops the help for typing and dragging
    a number the row refuses under split.
    """

    entries: tuple[tuple[str, str], ...] | None = None
    description: tuple[str, ...] | None = None
    topics: tuple[tuple[str, tuple[str, ...]], ...] = ()
    mode_entries: tuple[tuple[str, str], ...] | None = None
    mode_title: str | None = None
    numeric: bool = True


def layout_help_spec(spec: RowSpec, *, split: bool) -> RowSpec:
    """*spec* with its help for split screen on or off."""
    variant = spec.split_help
    if not split or variant is None:
        return spec
    return replace(
        spec,
        help_entries=variant.entries,
        help_description=variant.description,
        help_topics=variant.topics,
        help_mode_entries=variant.mode_entries,
        help_mode_title=variant.mode_title,
        numeric=spec.numeric if variant.numeric else None,
        split_help=None,
    )


@dataclass(frozen=True)
class RowSpec:
    affordance: RowAffordance
    panel_label: str
    present_style: RowPresentStyle
    format_value: Callable[[TuningViewState, RowDescriptor], str] | None = None
    # Label from view state, for rows whose label is data (a list item's time).
    format_label: Callable[[TuningViewState, RowDescriptor], str] | None = None
    # Set on two-line rows: position sits in the arrows on the label line, with
    # the markers after the label. format_value is the second line.
    format_position: Callable[[TuningViewState, RowDescriptor], str] | None = None
    format_markers: Callable[[TuningViewState, RowDescriptor], str] | None = None
    # The preset's tags, named in the ``[F]`` marker's tooltip.
    marker_tags: Callable[[TuningViewState, RowDescriptor], tuple[str, ...]] | None = None
    marker_blacklist: (
        Callable[[TuningViewState, RowDescriptor], tuple[BlacklistReason, str] | None]
        | None
    ) = None
    nav_buttons: tuple[RowNavButton, ...] = ()
    # A second dropdown just after ``choice``, on a list item. It needs ``jump``.
    second_choice: RowChoice | None = None
    # Icon buttons sit just left of the right-aligned value cluster, not after the label.
    nav_buttons_before_value: bool = False
    # A text row that may be left empty. It says so, dimmed, while it is.
    optional: bool = False
    # Hover text for the row (empty for none): a gesture its label does not
    # show, or why its preset file cannot play.
    tooltip: Callable[[TuningViewState, RowDescriptor], str] | None = None
    apply_horizontal: FieldMutator | None = None
    apply_action: ActionMutator | None = None
    # Set on colour rows. The inspector paints a swatch that opens the picker.
    colour_target: ColourTargetFn | None = None
    # A mouse click only focuses the row. Double-click runs apply_action.
    activate_on_double_click: bool = False
    # A mouse click only focuses the row; a double-click runs this instead of
    # apply_action, which stays on Enter.
    double_click_action: ActionMutator | None = None
    # With double_click_action: what a single click runs besides focusing.
    click_action: ActionMutator | None = None
    # The page a double-click opens, in place of typing the row's number, which
    # stays on Enter. It changes nothing, so no lock refuses it.
    double_click_page: Callable[[RowDescriptor], str] | None = None
    # What the help column says a double-click does, with double_click_page.
    help_double_click: str = ""
    fit_strategy: FitStrategy = FitStrategy.PLAIN
    visibility_icon: VisibilityIconFn | None = None
    header_glyph: str | None = None
    header_glyph_color: tuple[int, int, int] | None = None
    shows_dirty_suffix: bool = False
    help_title: str = ""
    help_entries: tuple[tuple[str, str], ...] | None = None
    help_description: tuple[str, ...] | None = None
    help_mode_entries: tuple[tuple[str, str], ...] | None = None
    # Sub-headings under help_description, each with its own short paragraphs,
    # for a row that holds several controls (a Mixer card).
    help_topics: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # A sub-heading over help_mode_entries; none draws them straight under the prose.
    help_mode_title: str | None = None
    # The row's help with split screen on, in place of the help above.
    split_help: SplitHelp | None = None
    navigable: bool = True
    is_header: bool = False
    is_pinned: bool = False
    toggle_enabled: ActionMutator | None = None
    toggle_solo: ActionMutator | None = None
    toggle_hold_text: ActionMutator | None = None
    can_enter_move_mode: bool = False
    # Draws a leading drag handle that reorders the row with the mouse.
    drag_reorder: bool = False
    repeatable: bool = False
    # In a page whose dynamic rows are divided, a double rule goes before
    # this row instead of a single one, as before the Mixer's Output card.
    double_divider_before: bool = False
    parent_group: str | None = None
    blocked_by_section_lock: bool | None = None
    navigable_when_section_locked: bool | None = None
    choice: RowChoice | None = None
    # False while the row has nothing to edit (a cue row with no cue): it
    # draws disabled, without arrows. Its mutators must no-op then too.
    available: Callable[[TuningViewState, RowDescriptor], bool] | None = None
    # True while a change is refused for a reason other than the section
    # lock (a take is running). The row draws as usual and
    # its mutator explains itself; the pointer stays an arrow over it.
    inert: Callable[[TuningViewState, RowDescriptor], bool] | None = None
    # Set on a number stepper: the pointer shows it drags sideways, and a
    # double-click or Enter opens a field to type the value.
    numeric: NumericEntry | None = None
    # Set on a row whose ``numeric`` is a time in the song: the time one step
    # on from another. A long hold or a fast drag then takes many steps at once.
    step_time: StepTimeFn | None = None


# What an empty optional text row shows.
OPTIONAL_TEXT = "optional"


def row_inert(state: object, desc: RowDescriptor) -> bool:
    """Whether a change to *desc* would be refused now (``RowSpec.inert``)."""
    inert = ROW_SPECS[desc.kind].inert
    return inert is not None and bool(inert(state, desc))


def row_available(state: object, desc: RowDescriptor) -> bool:
    """Whether *desc* has something to edit now (``RowSpec.available``)."""
    available = ROW_SPECS[desc.kind].available
    return available is None or bool(available(state, desc))


# Domain modules import RowSpec from this module, so assembly happens after the
# dataclass is defined.
from cleave.viz.row_specs.layers import SPECS as _LAYERS_SPECS
from cleave.viz.row_specs.layout import SPECS as _LAYOUT_SPECS
from cleave.viz.row_specs.mixer import SPECS as _MIXER_SPECS
from cleave.viz.row_specs.stack import SPECS as _STACK_SPECS
from cleave.viz.row_specs.text_layers import SPECS as _TEXT_LAYER_SPECS
from cleave.viz.row_specs.post_fx import SPECS as _POST_FX_SPECS
from cleave.viz.row_specs.project import SPECS as _PROJECT_SPECS
from cleave.viz.row_specs.settings import SPECS as _SETTINGS_SPECS
from cleave.viz.row_specs.timeline import SPECS as _TIMELINE_SPECS
from cleave.viz.row_specs.track import SPECS as _TRACK_SPECS

ROW_SPECS: dict[RowKind, RowSpec] = {
    **_SETTINGS_SPECS,
    **_PROJECT_SPECS,
    **_TRACK_SPECS,
    **_TEXT_LAYER_SPECS,
    **_POST_FX_SPECS,
    **_LAYERS_SPECS,
    **_LAYOUT_SPECS,
    **_MIXER_SPECS,
    **_STACK_SPECS,
    **_TIMELINE_SPECS,
}

_missing = set(RowKind) - set(ROW_SPECS)
_duplicate_overlap = (
    len(_SETTINGS_SPECS)
    + len(_PROJECT_SPECS)
    + len(_TRACK_SPECS)
    + len(_TEXT_LAYER_SPECS)
    + len(_POST_FX_SPECS)
    + len(_LAYERS_SPECS)
    + len(_LAYOUT_SPECS)
    + len(_MIXER_SPECS)
    + len(_STACK_SPECS)
    + len(_TIMELINE_SPECS)
) - len(ROW_SPECS)
assert not _missing and _duplicate_overlap == 0, (
    f"RowSpec registry is incomplete or overlapping: missing={_missing!r} "
    f"overlap={_duplicate_overlap}"
)


def row_spec(kind: RowKind) -> RowSpec:
    spec = ROW_SPECS.get(kind)
    assert spec is not None, f"missing RowSpec for {kind!r}"
    return spec


HEADER_ROW_KINDS = frozenset(k for k, spec in ROW_SPECS.items() if spec.is_header)
REPEAT_ROW_KINDS = frozenset(k for k, spec in ROW_SPECS.items() if spec.repeatable)
TRACK_SUB_ROW_KINDS = frozenset(
    k for k, spec in ROW_SPECS.items() if spec.parent_group == "track"
)
TRACK_LOCK_KINDS = TRACK_SUB_ROW_KINDS | frozenset({RowKind.TRACK_HEADER})
PRESET_FILE_ROW_KINDS = frozenset(
    {RowKind.TRACK_PRESET, RowKind.TRACK_PRESET_LIST_ITEM, RowKind.TIMELINE_CLIP_PRESET}
)

_SECTION_LOCK_BLOCKING_AFFORDANCES = frozenset(
    {
        RowAffordance.VALUE_STEP,
        RowAffordance.VALUE_TEXT,
        RowAffordance.VALUE_COLOUR,
        RowAffordance.PATH_DIR,
        RowAffordance.PATH_PRESET,
    }
)


def _in_lockable_group(parent_group: str | None) -> bool:
    if parent_group is None:
        return False
    return (
        parent_group == "track"
        or parent_group.startswith("text_layer")
        or parent_group.startswith("post_fx")
        or parent_group.startswith("mixer")
        or parent_group == "split_screen"
    )


def row_is_pinned(kind: RowKind) -> bool:
    spec = row_spec(kind)
    return spec.is_header or spec.is_pinned


def _derived_blocked_by_section_lock(spec: RowSpec) -> bool:
    if spec.blocked_by_section_lock is not None:
        return spec.blocked_by_section_lock
    return (
        _in_lockable_group(spec.parent_group)
        and spec.affordance in _SECTION_LOCK_BLOCKING_AFFORDANCES
    )


def _derived_navigable_when_section_locked(spec: RowSpec) -> bool:
    if spec.navigable_when_section_locked is not None:
        return spec.navigable_when_section_locked
    return spec.affordance == RowAffordance.HEADING


def row_blocked_by_section_lock(kind: RowKind) -> bool:
    return _derived_blocked_by_section_lock(row_spec(kind))


def row_navigable_when_section_locked(kind: RowKind) -> bool:
    return _derived_navigable_when_section_locked(row_spec(kind))


def _state_track_locked(state: object, slot: str) -> bool:
    tracks = getattr(state, "tracks", None)
    if tracks is not None:
        track = tracks[slot]
        runtime = getattr(track, "runtime", None)
        if runtime is not None:
            return bool(runtime.locked)
        return bool(track.locked)
    return bool(state.layers[slot].locked)


def _state_text_layer_locked(state: object, key: str) -> bool:
    text_layers = state.text.text_layers
    if isinstance(text_layers, dict):
        block = text_layers.get(key)
        return block is not None and bool(block.layer.locked)
    return row_locked(state, key)


def row_lock_section(kind: RowKind) -> str | None:
    if kind in (RowKind.MIXER_CHANNEL, RowKind.MIXER_SPLIT) or kind in MIXER_SECTION_KINDS:
        return "mixer"
    if kind in TRACK_LOCK_KINDS:
        return "track"
    if kind in TEXT_LAYER_SECTION_KINDS:
        return "text_layer"
    if kind in POST_FX_SECTION_KINDS:
        return "post_fx"
    if kind in SPLIT_SCREEN_KINDS:
        return "split_screen"
    if kind in TIMELINE_SECTION_KINDS:
        return "timeline"
    return None


def section_locked(state: object, desc: RowDescriptor) -> bool:
    """Whether the section owning *desc* is locked.

    Accepts either a ``TuningViewState`` or a ``TuningSession``.

    Section locks are ignored in preset curation mode so layer browse and
    favourite / blacklist / restore stay available.
    """
    settings = getattr(state, "settings", None)
    if settings is not None and getattr(settings, "editor_mode", None) == (
        "preset_curation"
    ):
        return False
    section = row_lock_section(desc.kind)
    if section is None:
        return False
    if section == "track":
        slot = desc.slot
        if slot is None:
            return False
        return _state_track_locked(state, slot)
    if section == "mixer":
        # A visualizer's card edits its layer from the Mixer: either lock holds it.
        if bool(state.mixer_locked):
            return True
        return desc.slot is not None and _state_track_locked(state, desc.slot)
    if section == "text_layer":
        if desc.text_layer is None:
            return False
        if desc.kind in TEXT_CLIP_EDIT_KINDS and bool(state.timeline.locked):
            return True
        return _state_text_layer_locked(state, desc.text_layer)
    if section == "post_fx":
        return bool(state.post_fx.locked)
    if section == "split_screen":
        return bool(state.layout.locked)
    if section == "timeline":
        # The clip rows edit one layer's clips: either lock holds them.
        if bool(state.timeline.locked):
            return True
        return desc.slot is not None and _state_track_locked(state, desc.slot)
    return False


def section_lock_blocks_mutation(state: object, desc: RowDescriptor) -> bool:
    return section_locked(state, desc) and row_blocked_by_section_lock(desc.kind)


def refused_by_lock(controls: TuningControls, desc: RowDescriptor) -> bool:
    """Whether a lock refuses a change to *desc*. On a text layer's row it says
    which lock."""
    if not section_lock_blocks_mutation(controls.session, desc):
        return False
    if desc.text_layer is not None:
        layer = controls.text_layers.layer(
            text_layer_id_of(desc.text_layer) or ""
        )
        if desc.kind in TEXT_CLIP_EDIT_KINDS:
            layer.clips_refused()
        else:
            layer.refused("change it")
    return True


def row_triggers_layer_delete(kind: RowKind) -> bool:
    """True when Delete should prompt to remove the focused track block's layer."""
    if kind == RowKind.TRACK_HEADER:
        return True
    return row_spec(kind).parent_group == "track"


def row_panel_label(kind: RowKind, desc: RowDescriptor | None = None) -> str:
    if desc is not None:
        if kind == RowKind.TRACK_EFFECT:
            return row_dynamic_panel_label(desc)
    return row_spec(kind).panel_label


def row_label(state: TuningViewState, desc: RowDescriptor) -> str:
    """The label an inspector row shows, from view state when the row has one."""
    spec = row_spec(desc.kind)
    if spec.format_label is not None:
        return spec.format_label(state, desc)
    return row_panel_label(desc.kind, desc)


def format_row_value(state: TuningViewState, desc: RowDescriptor) -> str:
    spec = row_spec(desc.kind)
    assert spec.format_value is not None, f"no format_value for {desc.kind!r}"
    value = spec.format_value(state, desc)
    return OPTIONAL_TEXT if spec.optional and not value else value


def row_unset(state: TuningViewState, desc: RowDescriptor) -> bool:
    """Whether *desc* is an optional text row with nothing typed in it."""
    spec = row_spec(desc.kind)
    return (
        spec.optional
        and spec.format_value is not None
        and not spec.format_value(state, desc)
    )


def row_is_two_line(kind: RowKind) -> bool:
    return row_spec(kind).format_position is not None


def format_row_position(state: TuningViewState, desc: RowDescriptor) -> str:
    spec = row_spec(desc.kind)
    assert spec.format_position is not None, f"no format_position for {desc.kind!r}"
    return spec.format_position(state, desc)


def format_row_markers(state: TuningViewState, desc: RowDescriptor) -> str:
    spec = row_spec(desc.kind)
    if spec.format_markers is None:
        return ""
    return spec.format_markers(state, desc)


def row_marker_tags(state: TuningViewState, desc: RowDescriptor) -> tuple[str, ...]:
    spec = row_spec(desc.kind)
    if spec.marker_tags is None:
        return ()
    return spec.marker_tags(state, desc)


def row_marker_blacklist(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[BlacklistReason, str] | None:
    """Why the row's preset is blacklisted, for the ``[B]`` tooltip."""
    spec = row_spec(desc.kind)
    if spec.marker_blacklist is None:
        return None
    return spec.marker_blacklist(state, desc)


def row_dynamic_panel_label(desc: RowDescriptor) -> str:
    assert desc.kind == RowKind.TRACK_EFFECT
    assert desc.effect_id is not None and desc.driver_slug is not None
    return effect_label(desc.effect_id, desc.driver_slug)


def apply_field_horizontal(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> bool:
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.apply_horizontal is None:
        return False
    if refused_by_lock(controls, desc):
        return False
    spec.apply_horizontal(controls, desc, forward, large)
    return True


def apply_field_travel(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    travel_sec: float,
) -> bool:
    """One Left/Right step or, on a row that sets a time, as many as fit in
    *travel_sec* of the song, as one edit."""
    spec = ROW_SPECS.get(desc.kind)
    if (
        travel_sec <= 0.0
        or spec is None
        or spec.step_time is None
        or spec.numeric is None
    ):
        return apply_field_horizontal(controls, desc, forward, False)
    if refused_by_lock(controls, desc):
        return False
    start = spec.numeric.read(controls, desc)
    target = spec.step_time(controls, start, forward)
    while True:
        beyond = spec.step_time(controls, target, forward)
        # A step that goes nowhere would never use up the distance.
        if beyond == target or abs(beyond - start) > travel_sec:
            break
        target = beyond
    spec.numeric.write(controls, desc, target)
    return True


def apply_field_choice(
    controls: TuningControls,
    desc: RowDescriptor,
    delta: int,
    *,
    mixed: bool = False,
) -> bool:
    """Move a choice row ``delta`` options, as a segment click or a combo pick
    does. On a *mixed* row no move is a change too, through its ``jump``."""
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.choice is None or (delta == 0 and not mixed):
        return False
    if refused_by_lock(controls, desc):
        return False
    if spec.choice.jump is not None:
        spec.choice.jump(controls, desc, delta)
        return True
    assert spec.apply_horizontal is not None
    for _ in range(abs(delta)):
        spec.apply_horizontal(controls, desc, delta > 0, False)
    return True


def second_choice_target(desc: RowDescriptor) -> tuple[RowDescriptor, str]:
    """What an open list of a row's second dropdown is keyed by."""
    return (desc, "second")


def apply_field_second_choice(
    controls: TuningControls,
    desc: RowDescriptor,
    delta: int,
) -> bool:
    """Move the row's second dropdown ``delta`` options."""
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.second_choice is None or delta == 0:
        return False
    if refused_by_lock(controls, desc):
        return False
    assert spec.second_choice.jump is not None
    spec.second_choice.jump(controls, desc, delta)
    return True


def apply_field_action(
    controls: TuningControls,
    desc: RowDescriptor,
) -> bool:
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.apply_action is None:
        return False
    if refused_by_lock(controls, desc):
        return True
    spec.apply_action(controls, desc)
    return True


def apply_field_click(
    controls: TuningControls,
    desc: RowDescriptor,
) -> bool:
    """Run the row's single-click action. False when it has none."""
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.click_action is None:
        return False
    if refused_by_lock(controls, desc):
        return True
    spec.click_action(controls, desc)
    return True


def apply_field_double_click(
    controls: TuningControls,
    desc: RowDescriptor,
) -> bool:
    """Run the row's double-click action. False when it has none."""
    spec = ROW_SPECS.get(desc.kind)
    if spec is not None and spec.double_click_page is not None:
        controls.navigator.follow_link(spec.double_click_page(desc))
        return True
    if spec is None or spec.double_click_action is None:
        return False
    if refused_by_lock(controls, desc):
        return True
    spec.double_click_action(controls, desc)
    return True


def apply_field_nav_button(
    controls: TuningControls,
    desc: RowDescriptor,
    index: int,
) -> bool:
    """Run the icon button at *index*. False when the section lock blocks it."""
    if refused_by_lock(controls, desc):
        return False
    button = row_spec(desc.kind).nav_buttons[index]
    button.action(controls, desc)
    return True


def apply_field_toggle_enabled(
    controls: TuningControls,
    desc: RowDescriptor,
) -> bool:
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.toggle_enabled is None:
        return False
    spec.toggle_enabled(controls, desc)
    return True


def apply_field_toggle_solo(
    controls: TuningControls,
    desc: RowDescriptor,
) -> bool:
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.toggle_solo is None:
        return False
    spec.toggle_solo(controls, desc)
    return True


def apply_field_toggle_hold_text(
    controls: TuningControls,
    desc: RowDescriptor,
) -> bool:
    spec = ROW_SPECS.get(desc.kind)
    if spec is None or spec.toggle_hold_text is None:
        return False
    spec.toggle_hold_text(controls, desc)
    return True
