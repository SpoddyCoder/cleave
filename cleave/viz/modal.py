"""Centered confirm modal host for live tuning UI."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import Enum

import pygame

from cleave.choice import ChoiceKind, choice_index, choice_kind, step_index
from cleave.viz.brand import Logo
from cleave.viz.choice_list import (
    ChoiceListKey,
    ChoiceListState,
    ChoiceListView,
    choice_list_view,
    handle_choice_list_key,
)
from cleave.viz.text_edit import (
    TEXT_EDIT_KEYS,
    apply_text_edit_key,
    apply_text_shortcut,
    insert_text_at_caret,
    reset_caret_blink,
    select_range,
    selection_range,
    set_caret,
    text_caret_visible,
    word_bounds,
)
from cleave.viz.input_modality import InputModality, PointerMotionTracker
from cleave.viz.key_repeat import KeyRepeatController, RepeatClock, mod_shift


class ModalKind(Enum):
    CONFIRM = "confirm"
    FORM = "form"
    UNSAVED_QUIT = "unsaved_quit"
    PROGRESS = "progress"
    TEXT = "text"
    LIST = "list"


class ButtonRole(Enum):
    """Fill of a modal button. One primary or danger button per dialog."""

    PLAIN = "plain"
    PRIMARY = "primary"
    DANGER = "danger"


FormValues = dict[str, int]


@dataclass(frozen=True)
class FormField:
    """One parameter of a form. ``value`` is an index into ``options``.

    Up to three options show as segments, more as a combo (``choice_kind``);
    ``combo`` forces a combo for options too long to sit side by side.
    A ``vertical`` field lists its options as radio buttons, one per line
    right of its label; Up/Down move through them and leave the field at
    either end. A ``stepper`` field is a number shown as ``< value >`` instead; its options
    run low to high, and PageUp/PageDown move ``large_step`` options at once.
    ``help`` and ``option_help`` (one line per option, or empty) fill the help
    column while the field is focused. ``section`` groups the field under a
    heading; consecutive fields with the same section share one heading.
    A ``locked`` field shows its value as plain text and cannot be changed;
    it still takes focus so its help shows. A ``checkbox`` field is a tickbox
    over two options, off then on: a click or Space flips it, and Left/Right
    step it like any other field.
    """

    id: str
    label: str
    options: tuple[str, ...]
    value: int = 0
    visible: Callable[[FormValues], bool] | None = None
    help: tuple[str, ...] = ()
    option_help: tuple[str, ...] = ()
    section: str | None = None
    stepper: bool = False
    large_step: int = 1
    vertical: bool = False
    locked: bool = False
    checkbox: bool = False
    combo: bool = False


@dataclass(frozen=True)
class InfoTable:
    """A dialog's table under its title: a form's counts and times, or what
    each button of a button dialog means.

    Each row is a label, drawn in the label colour, then its values, drawn
    in the value colour; labels and each value column line up. ``columns``
    heads the value columns, and has no heading line when empty. A column
    marked in ``numeric`` is right-aligned. Rows named in ``emphasis`` draw
    their values in the subheading colour, such as a count and a total that
    frame the rows between them; their labels stay in the label colour.
    """

    rows: tuple[tuple[str, tuple[str, ...]], ...]
    columns: tuple[str, ...] = ()
    numeric: tuple[bool, ...] = ()
    emphasis: tuple[str, ...] = ()

    def row(self, label: str) -> tuple[str, ...] | None:
        """The values in row *label*, if there is one."""
        for row_label, values in self.rows:
            if row_label == label:
                return values
        return None

    def value_columns(self) -> int:
        return max((len(values) for _, values in self.rows), default=len(self.columns))


@dataclass(frozen=True)
class FormSpec:
    """A dialog of parameters. Nothing is applied until confirm.

    ``info`` is a line of feedback on the draft values, such as a count of the
    cues a command would change. It runs when a value changes, not every frame,
    and draws in yellow under the fields, after a divider: the fields are what
    the user chooses, and the info is what that will produce. ``table`` is
    figures that go with it, such as counts and times per item; it runs with
    ``info`` and draws under it as an :class:`InfoTable`.
    ``on_change`` runs after a field changes, with its id, and may adjust
    other draft values in place, such as keeping a start before an end.
    ``help`` describes the whole dialog in the help column.
    ``banner`` draws a logo under the title.
    ``visible_rows`` is how many fields show at once, more scrolling; None
    shows them all. With ``scroll_section`` it counts that section's fields,
    and only they scroll: the rest of the form always shows. The fields that
    scroll take one line each.
    """

    title: str
    fields: tuple[FormField, ...]
    confirm_label: str
    on_confirm: Callable[[FormValues], None]
    on_cancel: Callable[[], None] | None = None
    cancel_label: str = "Cancel"
    body: str | None = None
    info: Callable[[FormValues], str | None] | None = None
    table: Callable[[FormValues], InfoTable | None] | None = None
    destructive: bool = False
    help: tuple[str, ...] = ()
    on_change: Callable[[str, FormValues], None] | None = None
    banner: Logo | None = None
    visible_rows: int | None = None
    scroll_section: str | None = None


@dataclass(frozen=True)
class ModalHelpSection:
    """One help column section for an open form: a title, lines, option
    entries, and the dialog's keys."""

    title: str
    lines: tuple[str, ...] = ()
    entries: tuple[tuple[str, str], ...] = ()
    keys: tuple[tuple[str, str], ...] = ()


def _help_title(label: str) -> str:
    return " ".join(word[:1].upper() + word[1:] for word in label.split())


@dataclass(frozen=True)
class FormRowView:
    """One field row. ``heading`` is a section heading drawn above the row;
    ``indented`` rows sit under a heading.
    """

    label: str
    kind: ChoiceKind
    options: tuple[str, ...]
    value: int
    focused: bool
    heading: str | None = None
    indented: bool = False
    stepper: bool = False
    vertical: bool = False
    locked: bool = False
    checkbox: bool = False


@dataclass
class FormState:
    spec: FormSpec
    values: FormValues
    field_index: int | None
    info: str | None = None
    table: InfoTable | None = None
    # The first field shown of the ones that scroll.
    top: int = 0

    @property
    def scrolling(self) -> range:
        """The visible fields that scroll: a section's, or all of them."""
        section = self.spec.scroll_section
        fields = self.visible_fields()
        if section is None:
            return range(len(fields))
        inside = [i for i, field in enumerate(fields) if field.section == section]
        return range(inside[0], inside[-1] + 1) if inside else range(0)

    @property
    def shown_rows(self) -> int:
        """How many of the fields that scroll show at once."""
        count = len(self.scrolling)
        limit = self.spec.visible_rows
        return count if limit is None else min(count, limit)

    def shown_indices(self) -> tuple[int, ...]:
        """The visible fields on screen, by their place among them."""
        scrolling = self.scrolling
        hidden = set(scrolling) - set(scrolling[self.top : self.top + self.shown_rows])
        return tuple(i for i in range(len(self.visible_fields())) if i not in hidden)

    def scroll(self, delta: int) -> None:
        limit = len(self.scrolling) - self.shown_rows
        self.top = max(0, min(self.top + delta, limit))

    def scroll_to_field(self) -> None:
        scrolling = self.scrolling
        if self.field_index is not None and self.field_index in scrolling:
            row = self.field_index - scrolling.start
            self.top = max(row - self.shown_rows + 1, min(self.top, row))
        self.scroll(0)

    def visible_fields(self) -> tuple[FormField, ...]:
        return tuple(
            field
            for field in self.spec.fields
            if field.visible is None or field.visible(self.values)
        )

    def refresh_info(self) -> None:
        info = self.spec.info
        self.info = None if info is None else info(self.values)
        table = self.spec.table
        self.table = None if table is None else table(self.values)


def _form_field_kind(field: FormField) -> ChoiceKind | None:
    """How a field draws: None for a stepper, a vertical list, a checkbox, or
    a locked field."""
    if field.stepper or field.vertical or field.locked or field.checkbox:
        return None
    return choice_kind(len(field.options), combo=field.combo)


def _form_row_views(
    form: FormState, fields: tuple[FormField, ...], shown: Sequence[int]
) -> tuple[FormRowView, ...]:
    """The rows of *fields* at the places *shown*. The first one shown of a
    section has its heading."""
    rows: list[FormRowView] = []
    previous: str | None = None
    for index in shown:
        field = fields[index]
        section = field.section
        rows.append(
            FormRowView(
                field.label,
                choice_kind(len(field.options), combo=field.combo),
                field.options,
                form.values[field.id],
                index == form.field_index,
                heading=section if section is not None and section != previous else None,
                indented=section is not None,
                stepper=field.stepper,
                vertical=field.vertical,
                locked=field.locked,
                checkbox=field.checkbox,
            )
        )
        previous = section
    return tuple(rows)


def _text_choice_view(state: TextModalState, index: int) -> FormRowView | None:
    """The field at *index* as a form's row, when it is a choice."""
    field = state.fields[index]
    options = field.spec.options
    if not options:
        return None
    return FormRowView(
        field.spec.label,
        choice_kind(len(options)),
        options,
        choice_index(options, field.draft),
        state.focus_region is TextFocusRegion.FIELD and index == state.field_index,
    )


# Rows a list dialog shows at once; more scroll.
LIST_VISIBLE_ROWS = 10


def list_detail_text(detail: str) -> str:
    """A list row's detail, after a space."""
    return f" {detail}" if detail else ""


@dataclass(frozen=True)
class ListAction:
    """An icon button on every row of a list dialog.

    ``run`` gets the row index, after the dialog closes. ``label`` is the
    tooltip and help text; ``key`` runs it on the focused row, and
    ``key_name`` names that key in help.
    """

    glyph: str
    label: str
    run: Callable[[int], None]
    key: int | None = None
    key_name: str | None = None


@dataclass(frozen=True)
class ListRow:
    """One row of a list dialog: its name, then a muted detail after it.

    ``checked`` is the row's starting tick in a checklist.
    """

    label: str
    detail: str = ""
    checked: bool = False


@dataclass(frozen=True)
class ListSpec:
    """A dialog listing items, each with the same icon buttons on its right,
    over a row of buttons (``buttons``, left to right).

    ``empty`` is the body shown while there are no rows. ``focus_row`` and
    ``focus_action`` pick the starting icon; Enter runs the focused one.

    With ``on_check`` it is a checklist: each row leads with a tickbox that a
    click, Space, or Enter flips, and ``on_check(row, checked)`` reports each
    flip so the caller keeps the draft its buttons apply. A checklist has no
    icons.
    """

    title: str
    rows: tuple[ListRow, ...]
    actions: tuple[ListAction, ...]
    buttons: tuple[ModalOption, ...]
    on_cancel: Callable[[], None] | None = None
    empty: str | None = None
    focus_row: int = 0
    focus_action: int = 0
    help: tuple[str, ...] = ()
    on_check: Callable[[int, bool], None] | None = None

    @property
    def checklist(self) -> bool:
        return self.on_check is not None


@dataclass(frozen=True)
class ListRowView:
    label: str
    detail: str
    focused: bool
    # The row's tick in a checklist, else None.
    checked: bool | None = None


@dataclass
class ListState:
    spec: ListSpec
    # None while the button row has the keys.
    row: int | None
    action: int
    top: int = 0
    checked: list[bool] = field(default_factory=list)

    @property
    def navigable(self) -> bool:
        """The keys can rest on a row: it has icons or a tickbox."""
        return bool(self.spec.actions) or self.spec.checklist

    def scroll_to_row(self) -> None:
        if self.row is None:
            return
        if self.row < self.top:
            self.top = self.row
        elif self.row >= self.top + LIST_VISIBLE_ROWS:
            self.top = self.row - LIST_VISIBLE_ROWS + 1

    def scroll(self, delta: int) -> None:
        limit = max(0, len(self.spec.rows) - LIST_VISIBLE_ROWS)
        self.top = max(0, min(self.top + delta, limit))


class TextFocusRegion(Enum):
    FIELD = "field"
    BUTTONS = "buttons"


def _clamp_fraction(fraction: float | None) -> float | None:
    if fraction is None:
        return None
    return max(0.0, min(1.0, float(fraction)))


def clamp_modal_focus_index(index: int, option_count: int) -> int:
    """Return ``index`` when in range, otherwise ``0`` (first option)."""
    if option_count <= 0 or index < 0 or index >= option_count:
        return 0
    return index


@dataclass
class ModalOption:
    label: str
    action: Callable[[], None]
    role: ButtonRole = ButtonRole.PLAIN


@dataclass(frozen=True)
class ModalLabeledLine:
    """Setting-style modal body line: label prefix ``label: `` plus value text."""

    label: str
    value: str

    def prefix(self) -> str:
        return f"{self.label}: "

    def display_text(self) -> str:
        return f"{self.label}: {self.value}"


# Every field's text.
TextAnswer = tuple[str, ...]


@dataclass(frozen=True)
class TextField:
    """One field of a dialog that has several: text, or with ``options`` a
    choice, whose text is always one of them."""

    label: str
    initial: str = ""
    single_line: bool = False
    # Its label says so, and Enter in another optional field passes over it.
    optional: bool = False
    # The most characters it takes, or None for any number.
    max_length: int | None = None
    # A short tip, in brackets after the label.
    tip: str = ""
    # A heading drawn above the field, which starts a section of the dialog.
    heading: str | None = None
    options: tuple[str, ...] = ()
    # Its text while the user has not typed any, from what the other fields
    # hold, so that it follows a choice.
    follow: Callable[[TextAnswer], str] | None = None
    # How many lines its box is tall, scrolling what does not fit, and as wide
    # as a dialog's text goes. None fits the box to the text.
    box_lines: int | None = None

    @property
    def shown_label(self) -> str:
        notes = ", ".join(filter(None, ("optional" if self.optional else "", self.tip)))
        return f"{self.label} ({notes})" if notes else self.label


@dataclass
class TextFieldState:
    spec: TextField
    draft: str
    caret_index: int
    anchor_index: int | None = None
    # What Esc goes back to: the text it opened with, or the one that follows
    # the other fields.
    initial: str = ""


@dataclass
class TextModalState:
    """An open text dialog. The editing helpers read and write the field at
    ``field_index`` through ``draft``, ``caret_index``, and ``anchor_index``."""

    cta: str
    fields: tuple[TextFieldState, ...]
    field_index: int
    editing: bool
    focus_region: TextFocusRegion
    button_index: int
    on_confirm: Callable[[TextAnswer], None]
    on_cancel: Callable[[], None] | None
    validate: Callable[[TextAnswer], str | None] | None = None
    error: str | None = None
    caret_blink_sec: float = 0.0
    body: str | None = None
    info: Callable[[TextAnswer], str] | None = None
    # The answer ``info`` last described, and what it said.
    info_shown: tuple[TextAnswer, str] | None = None

    def info_text(self) -> str | None:
        """What ``info`` says of the text now. It runs when the text changes."""
        if self.info is None:
            return None
        if self.info_shown is None or self.info_shown[0] != self.answer:
            self.info_shown = (self.answer, self.info(self.answer))
        return self.info_shown[1]

    @property
    def field(self) -> TextFieldState:
        return self.fields[self.field_index]

    @property
    def draft(self) -> str:
        return self.field.draft

    @draft.setter
    def draft(self, draft: str) -> None:
        self.field.draft = draft

    @property
    def caret_index(self) -> int:
        return self.field.caret_index

    @caret_index.setter
    def caret_index(self, index: int) -> None:
        self.field.caret_index = index

    @property
    def anchor_index(self) -> int | None:
        return self.field.anchor_index

    @anchor_index.setter
    def anchor_index(self, index: int | None) -> None:
        self.field.anchor_index = index

    @property
    def initial(self) -> str:
        return self.field.initial

    @property
    def options(self) -> tuple[str, ...]:
        return self.field.spec.options

    @property
    def single_line(self) -> bool:
        return self.field.spec.single_line

    @property
    def max_length(self) -> int | None:
        return self.field.spec.max_length

    @property
    def answer(self) -> TextAnswer:
        return tuple(field.draft for field in self.fields)

    def next_field(self) -> int | None:
        """Where Enter goes: the field after one that has to be filled in, or
        after an optional one the next that has to be. A choice always has an
        answer, so it is passed over. None when it is done."""
        for index in range(self.field_index + 1, len(self.fields)):
            if self.fields[index].spec.options:
                continue
            if not (self.field.spec.optional and self.fields[index].spec.optional):
                return index
        return None


@dataclass(frozen=True)
class TextFieldView:
    """A labelled field of a dialog, at ``index`` of them all."""

    index: int
    label: str
    draft: str
    single_line: bool
    caret_index: int
    heading: str | None = None
    # Drawn like a form's row when the field is a choice.
    choice: FormRowView | None = None
    box_lines: int | None = None


@dataclass
class ModalRequest:
    kind: ModalKind
    message: str | None
    options: list[ModalOption]
    on_dismiss: Callable[[], None] | None = None
    initial_focus_index: int = 0
    labeled_lines: tuple[ModalLabeledLine, ...] = ()
    progress_fraction: float | None = None
    body: str | None = None
    # A logo centred under the title.
    banner: Logo | None = None
    # A button dialog's table, drawn under its body.
    table: InfoTable | None = None
    # Lines describing a button dialog in the help column.
    help: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModalViewState:
    kind: ModalKind
    message: str | None
    options: tuple[str, ...]
    focus_index: int
    labeled_lines: tuple[ModalLabeledLine, ...] = ()
    progress_fraction: float | None = None
    cta: str | None = None
    draft: str | None = None
    single_line: bool = False
    editing: bool = False
    caret_index: int = 0
    focus_region: TextFocusRegion | None = None
    button_index: int = 0
    caret_visible: bool = True
    error: str | None = None
    # A text dialog with labelled fields. ``draft`` and the caret
    # are those of the field at ``text_field_index``.
    text_fields: tuple[TextFieldView, ...] = ()
    text_field_index: int = 0
    # What a text dialog says under its fields about the text in them.
    text_info: str | None = None
    # The text field's selected span (start, end), or None.
    selection: tuple[int, int] | None = None
    body: str | None = None
    option_roles: tuple[ButtonRole, ...] = ()
    # A form's shown rows. ``form_count`` of its rows scroll, starting at row
    # ``form_first``: ``form_shown`` of them show, from the ``form_top``th.
    form_rows: tuple[FormRowView, ...] = ()
    form_first: int = 0
    form_top: int = 0
    form_shown: int = 0
    form_count: int = 0
    # Every field, shown or hidden: the form is measured across all of them
    # so it keeps one width, and one value column, as fields show and hide.
    form_width_rows: tuple[FormRowView, ...] = ()
    form_info: str | None = None
    form_table: InfoTable | None = None
    form_buttons_focused: bool = False
    # The open combo list of a form row; ``target`` is the row index.
    form_choice: ChoiceListView | None = None
    # A stepper arrow held down with the pointer: (row, step), step -1 or 1.
    form_step_held: tuple[int, int] | None = None
    banner: Logo | None = None
    # A list dialog's visible rows, from row ``list_top`` of ``list_count``.
    list_rows: tuple[ListRowView, ...] = ()
    # Every row's name and detail, shown or not, so the width never changes
    # while the rows scroll.
    list_texts: tuple[str, ...] = ()
    list_checklist: bool = False
    list_glyphs: tuple[str, ...] = ()
    list_action_labels: tuple[str, ...] = ()
    list_action: int = 0
    list_top: int = 0
    list_count: int = 0
    list_buttons_focused: bool = False
    # Counts up with each dialog opened, so a surface can tell a new dialog
    # from the same one drawn again.
    serial: int = 0


@dataclass
class _FormStepHold:
    """A stepper arrow held with the pointer. ``tick`` repeats its step."""

    row: int
    delta: int
    clock: RepeatClock


_UNSAVED_QUIT_MESSAGE = "Unsaved changes - save changes before exit?"


class ModalHost:
    """Modal prompt host; consumes keys while active."""

    def __init__(
        self,
        on_start_text_input: Callable[[], None] | None = None,
        on_stop_text_input: Callable[[], None] | None = None,
    ) -> None:
        self._request: ModalRequest | None = None
        self._text_state: TextModalState | None = None
        self._form_state: FormState | None = None
        self._form_choice: ChoiceListState | None = None
        self._form_key_repeat = KeyRepeatController()
        self._form_hold: _FormStepHold | None = None
        self._list_state: ListState | None = None
        self._focus_index = 0
        self._serial = 0
        self._on_start_text_input = on_start_text_input
        self._on_stop_text_input = on_stop_text_input
        self._text_input_started = False
        self._text_key_repeat = KeyRepeatController()
        self._text_field_wrap: Callable[[str], list[str]] | None = None
        self._input_modality = InputModality.POINTER
        self._pointer_motion = PointerMotionTracker()

    def set_text_field_wrap(
        self, wrap: Callable[[str], list[str]] | None
    ) -> None:
        """Use the same wrap as field draw; None falls back to logical lines."""
        self._text_field_wrap = wrap

    @property
    def active(self) -> bool:
        return self._request is not None

    @property
    def typing_text(self) -> bool:
        """A text dialog's field is taking typed characters."""
        state = self._text_state
        return (
            self._request is not None
            and self._request.kind == ModalKind.TEXT
            and state is not None
            and state.editing
        )

    @property
    def text_key_repeat_armed(self) -> bool:
        return self._text_key_repeat.is_armed

    def view_state(self) -> ModalViewState | None:
        if self._request is None:
            return None
        text = self._text_state
        if self._request.kind == ModalKind.TEXT and text is not None:
            return ModalViewState(
                kind=ModalKind.TEXT,
                serial=self._serial,
                message=None,
                options=(),
                focus_index=self._focus_index,
                cta=text.cta,
                draft=text.draft,
                single_line=text.single_line,
                editing=text.editing,
                caret_index=text.caret_index,
                focus_region=text.focus_region,
                button_index=text.button_index,
                caret_visible=text_caret_visible(text),
                error=text.error,
                text_fields=tuple(
                    TextFieldView(
                        index,
                        field.spec.shown_label,
                        field.draft,
                        field.spec.single_line,
                        field.caret_index,
                        field.spec.heading,
                        _text_choice_view(text, index),
                        field.spec.box_lines,
                    )
                    for index, field in enumerate(text.fields)
                    if field.spec.label
                ),
                text_field_index=text.field_index,
                body=text.body,
                text_info=text.info_text(),
                selection=selection_range(text) if text.editing else None,
                form_choice=choice_list_view(self._form_choice),
            )
        form = self._form_state
        form_rows: tuple[FormRowView, ...] = ()
        form_width_rows: tuple[FormRowView, ...] = ()
        if form is not None:
            form_rows = _form_row_views(
                form, form.visible_fields(), form.shown_indices()
            )
            form_width_rows = _form_row_views(
                form, form.spec.fields, range(len(form.spec.fields))
            )
        listing = self._list_state
        list_rows: tuple[ListRowView, ...] = ()
        if listing is not None:
            shown = listing.spec.rows[listing.top : listing.top + LIST_VISIBLE_ROWS]
            checklist = listing.spec.checklist
            list_rows = tuple(
                ListRowView(
                    row.label,
                    row.detail,
                    listing.top + index == listing.row,
                    listing.checked[listing.top + index] if checklist else None,
                )
                for index, row in enumerate(shown)
            )
        return ModalViewState(
            kind=self._request.kind,
            serial=self._serial,
            message=self._request.message,
            options=tuple(option.label for option in self._request.options),
            focus_index=self._focus_index,
            labeled_lines=self._request.labeled_lines,
            progress_fraction=self._request.progress_fraction,
            body=self._request.body,
            option_roles=tuple(option.role for option in self._request.options),
            form_rows=form_rows,
            form_width_rows=form_width_rows,
            form_first=0 if form is None else form.scrolling.start,
            form_top=0 if form is None else form.top,
            form_shown=0 if form is None else form.shown_rows,
            form_count=0 if form is None else len(form.scrolling),
            form_info=None if form is None else form.info,
            form_table=self._request.table if form is None else form.table,
            form_buttons_focused=form is not None and form.field_index is None,
            form_choice=choice_list_view(self._form_choice),
            form_step_held=(
                None
                if self._form_hold is None
                else (self._form_hold.row, self._form_hold.delta)
            ),
            banner=self._request.banner,
            list_rows=list_rows,
            list_texts=(
                ()
                if listing is None
                else tuple(row.label + list_detail_text(row.detail) for row in listing.spec.rows)
            ),
            list_checklist=listing is not None and listing.spec.checklist,
            list_glyphs=(
                () if listing is None else tuple(a.glyph for a in listing.spec.actions)
            ),
            list_action_labels=(
                () if listing is None else tuple(a.label for a in listing.spec.actions)
            ),
            list_action=0 if listing is None else listing.action,
            list_top=0 if listing is None else listing.top,
            list_count=0 if listing is None else len(listing.spec.rows),
            list_buttons_focused=listing is not None and listing.row is None,
        )

    def prompt(self, request: ModalRequest) -> None:
        self.stop_text_input()
        self._request = request
        self._serial += 1
        self._text_state = None
        self._form_state = None
        self._form_choice = None
        self._list_state = None
        self._stop_form_repeat()
        self._input_modality = InputModality.POINTER
        self._pointer_motion.reset()
        self._focus_index = clamp_modal_focus_index(
            request.initial_focus_index,
            len(request.options),
        )

    def enter_keyboard_modality(self) -> None:
        self._input_modality = InputModality.KEYBOARD

    def enter_pointer_modality(self) -> None:
        self._input_modality = InputModality.POINTER

    def note_pointer_motion(self, event: pygame.event.Event) -> None:
        if self._pointer_motion.moved(event):
            self.enter_pointer_modality()

    def prompt_confirm(
        self,
        message: str,
        confirm_label: str,
        on_confirm: Callable[[], None],
        on_cancel: Callable[[], None] | None = None,
        *,
        body: str | None = None,
        destructive: bool = False,
        labeled_lines: Sequence[ModalLabeledLine] = (),
        help: Sequence[str] = (),
    ) -> None:
        """Ask once, with a verb button and Cancel.

        A destructive prompt fills the button red and starts on Cancel, so a
        stray Enter does nothing. *help* describes the dialog in the help
        column.
        """

        def on_cancel_action() -> None:
            if on_cancel is not None:
                on_cancel()

        self.prompt_buttons(
            message,
            [
                ModalOption(
                    confirm_label,
                    on_confirm,
                    ButtonRole.DANGER if destructive else ButtonRole.PRIMARY,
                ),
                ModalOption("Cancel", on_cancel_action),
            ],
            on_dismiss=on_cancel,
            initial_focus_index=1 if destructive else 0,
            labeled_lines=labeled_lines,
            body=body,
            help=help,
        )

    def prompt_buttons(
        self,
        message: str,
        options: list[ModalOption],
        on_dismiss: Callable[[], None] | None = None,
        *,
        initial_focus_index: int = 0,
        labeled_lines: Sequence[ModalLabeledLine] = (),
        body: str | None = None,
        table: InfoTable | None = None,
        banner: Logo | None = None,
        help: Sequence[str] = (),
    ) -> None:
        """Ask with a right-aligned row of buttons, one per option.

        Give at most one option a PRIMARY or DANGER role. Esc runs
        ``on_dismiss``. *table* draws under *body*, and does not wrap.
        *banner* draws a logo under the title. *help*
        describes the dialog in the help column.
        """
        self.prompt(
            ModalRequest(
                kind=ModalKind.CONFIRM,
                message=message,
                options=options,
                on_dismiss=on_dismiss,
                initial_focus_index=initial_focus_index,
                labeled_lines=tuple(labeled_lines),
                body=body,
                table=table,
                banner=banner,
                help=tuple(help),
            )
        )

    def prompt_notice(
        self,
        message: str,
        on_close: Callable[[], None] | None = None,
        *,
        labeled_lines: Sequence[ModalLabeledLine] = (),
        body: str | None = None,
        banner: Logo | None = None,
    ) -> None:
        """Tell the user something, with one OK button. Esc also closes it."""

        def close() -> None:
            if on_close is not None:
                on_close()

        self.prompt_buttons(
            message,
            [ModalOption("OK", close, ButtonRole.PRIMARY)],
            on_dismiss=on_close,
            labeled_lines=labeled_lines,
            body=body,
            banner=banner,
        )

    def prompt_progress(
        self,
        title: str,
        *,
        body: str | None = None,
        labeled_lines: Sequence[ModalLabeledLine] = (),
        fraction: float | None = 0.0,
        on_cancel: Callable[[], None] | None = None,
        banner: Logo | None = None,
    ) -> None:
        """Show *title* over *body*, *labeled_lines*, and a progress bar.

        A None *fraction* is a named wait with no bar. The panel has a fixed
        width, so changing text never resizes it. With *on_cancel*, a Cancel
        button (and Esc) runs it.
        """
        options = [] if on_cancel is None else [ModalOption("Cancel", on_cancel)]
        self.prompt(
            ModalRequest(
                kind=ModalKind.PROGRESS,
                message=title,
                options=options,
                on_dismiss=on_cancel,
                labeled_lines=tuple(labeled_lines),
                progress_fraction=_clamp_fraction(fraction),
                body=body,
                banner=banner,
            )
        )

    def update_progress(
        self,
        fraction: float | None,
        *,
        title: str | None = None,
        body: str | None = None,
        labeled_lines: Sequence[ModalLabeledLine] | None = None,
    ) -> None:
        """Move the bar (None hides it). Given text replaces the old."""
        request = self._request
        if request is None or request.kind != ModalKind.PROGRESS:
            return
        request.progress_fraction = _clamp_fraction(fraction)
        if title is not None:
            request.message = title
        if body is not None:
            request.body = body
        if labeled_lines is not None:
            request.labeled_lines = tuple(labeled_lines)

    def prompt_text(
        self,
        cta: str,
        initial: str,
        on_confirm: Callable[[str], None],
        on_cancel: Callable[[], None] | None = None,
        *,
        single_line: bool = False,
        validate: Callable[[str], str | None] | None = None,
        select_all: bool = False,
        max_length: int | None = None,
    ) -> None:
        """Open a dialog that edits *initial*. With *select_all* it starts
        selected, so typing replaces it."""
        self._open_text(
            cta,
            (TextField("", initial, single_line, max_length=max_length),),
            lambda answer: on_confirm(answer[0]),
            on_cancel,
            validate=None if validate is None else lambda answer: validate(answer[0]),
            select_all=select_all,
        )

    def prompt_text_fields(
        self,
        cta: str,
        fields: tuple[TextField, ...],
        on_confirm: Callable[[TextAnswer], None],
        *,
        validate: Callable[[TextAnswer], str | None] | None = None,
        start: int = 0,
        select_all: bool = False,
        body: str | None = None,
        info: Callable[[TextAnswer], str] | None = None,
    ) -> None:
        """Open a dialog with labelled text fields, in the one at *start*. With
        *select_all* a field nobody has typed in is selected when it is
        reached, so typing replaces its sample. *body* is what the dialog is
        for, above the fields, and *info* describes what the text in them will
        do, under them, as it is typed."""
        self._open_text(
            cta,
            fields,
            on_confirm,
            validate=validate,
            start=start,
            select_all=select_all,
            body=body,
            info=info,
        )

    def _open_text(
        self,
        cta: str,
        fields: tuple[TextField, ...],
        on_confirm: Callable[[TextAnswer], None],
        on_cancel: Callable[[], None] | None = None,
        *,
        validate: Callable[[TextAnswer], str | None] | None = None,
        start: int = 0,
        select_all: bool = False,
        body: str | None = None,
        info: Callable[[TextAnswer], str] | None = None,
    ) -> None:
        self.prompt(
            ModalRequest(
                kind=ModalKind.TEXT,
                message=None,
                options=[],
                on_dismiss=on_cancel,
            )
        )
        state = TextModalState(
            cta=cta,
            fields=tuple(
                TextFieldState(
                    spec,
                    spec.initial,
                    len(spec.initial),
                    0 if select_all and spec.initial else None,
                    spec.initial,
                )
                for spec in fields
            ),
            field_index=start,
            editing=True,
            focus_region=TextFocusRegion.FIELD,
            button_index=0,
            on_confirm=on_confirm,
            on_cancel=on_cancel,
            validate=validate,
            body=body,
            info=info,
        )
        self._text_state = state
        self.start_text_input()

    def dismiss(self) -> None:
        self._dismiss()

    def prompt_form(self, spec: FormSpec) -> None:
        """Open a dialog of parameters. Cancel leaves everything untouched.

        Focus starts on the first field. A destructive form starts on Cancel.
        """
        fields_first = bool(spec.fields) and not spec.destructive
        state = FormState(
            spec=spec,
            values={field.id: field.value for field in spec.fields},
            field_index=0 if fields_first else None,
        )
        state.refresh_info()

        def confirm() -> None:
            spec.on_confirm(dict(state.values))

        def cancel() -> None:
            if spec.on_cancel is not None:
                spec.on_cancel()

        role = ButtonRole.DANGER if spec.destructive else ButtonRole.PRIMARY
        self.prompt(
            ModalRequest(
                kind=ModalKind.FORM,
                message=spec.title,
                options=[
                    ModalOption(spec.confirm_label, confirm, role),
                    ModalOption(spec.cancel_label, cancel),
                ],
                on_dismiss=spec.on_cancel,
                initial_focus_index=1 if spec.destructive else 0,
                body=spec.body,
                banner=spec.banner,
            )
        )
        self._form_state = state

    def prompt_list(self, spec: ListSpec) -> None:
        """Open a list dialog. With no rows the keys start on the buttons."""
        count = len(spec.rows)
        actions = len(spec.actions)
        navigable = bool(actions) or spec.checklist
        state = ListState(
            spec=spec,
            row=max(0, min(spec.focus_row, count - 1)) if count and navigable else None,
            action=max(0, min(spec.focus_action, actions - 1)) if actions else 0,
            checked=[row.checked for row in spec.rows],
        )
        state.scroll_to_row()
        self.prompt(
            ModalRequest(
                kind=ModalKind.LIST,
                message=spec.title,
                options=list(spec.buttons),
                on_dismiss=spec.on_cancel,
                body=None if count else spec.empty,
            )
        )
        self._list_state = state

    def focus_list_row(self, row: int) -> None:
        """Give the keys to row ``row``, keeping the focused icon's column."""
        state = self._list_state
        if state is None or not state.navigable:
            return
        if 0 <= row < len(state.spec.rows):
            state.row = row
            state.scroll_to_row()

    def toggle_list_row(self, row: int) -> None:
        """Flip the tick on checklist row ``row`` and give it the keys."""
        state = self._list_state
        on_check = None if state is None else state.spec.on_check
        if state is None or on_check is None or not 0 <= row < len(state.spec.rows):
            return
        state.row = row
        state.scroll_to_row()
        state.checked[row] = not state.checked[row]
        on_check(row, state.checked[row])

    def hover_list_action(self, row: int, action: int) -> None:
        """Focus icon ``action`` of row ``row`` under the pointer."""
        if self._input_modality is InputModality.KEYBOARD:
            return
        self._focus_list_action(row, action)

    def _focus_list_action(self, row: int, action: int) -> None:
        state = self._list_state
        if state is None or not 0 <= action < len(state.spec.actions):
            return
        if 0 <= row < len(state.spec.rows):
            state.row = row
            state.action = action

    def run_list_action(self, row: int, action: int) -> None:
        """Close the dialog, then run icon ``action`` on row ``row``."""
        state = self._list_state
        if state is None:
            return
        if not (0 <= row < len(state.spec.rows) and 0 <= action < len(state.spec.actions)):
            return
        run = state.spec.actions[action].run
        self._close_silently()
        run(row)

    def scroll_rows(self, delta: int) -> None:
        """Scroll the open list, or the fields of a form that scroll."""
        if self._form_state is not None:
            self._form_state.scroll(delta)
        if self._list_state is not None:
            self._list_state.scroll(delta)

    def _handle_list_keydown(self, event: pygame.event.Event) -> bool:
        state = self._list_state
        assert state is not None
        key = event.key
        self.enter_keyboard_modality()
        count = len(state.spec.rows) if state.navigable else 0
        if key == pygame.K_ESCAPE:
            self.cancel()
        elif key == pygame.K_TAB:
            # Tab swaps between the rows (at the top one shown) and the buttons.
            if count:
                state.row = state.top if state.row is None else None
        elif key in (pygame.K_UP, pygame.K_DOWN):
            # The rows, then the button row as one stop, wrapping.
            delta = -1 if key == pygame.K_UP else 1
            position = count if state.row is None else state.row
            position = (position + delta) % (count + 1)
            state.row = None if position == count else position
            state.scroll_to_row()
        elif key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN) and state.row is not None:
            delta = -LIST_VISIBLE_ROWS if key == pygame.K_PAGEUP else LIST_VISIBLE_ROWS
            state.row = max(0, min(state.row + delta, count - 1))
            state.scroll_to_row()
        elif state.spec.checklist and state.row is not None and key in (
            pygame.K_SPACE,
            pygame.K_RETURN,
            pygame.K_KP_ENTER,
        ):
            self.toggle_list_row(state.row)
        elif key in (pygame.K_LEFT, pygame.K_RIGHT):
            delta = -1 if key == pygame.K_LEFT else 1
            if state.row is None:
                if self._option_count():
                    self._focus_index = (self._focus_index + delta) % self._option_count()
            elif state.spec.actions:
                state.action = max(0, min(state.action + delta, len(state.spec.actions) - 1))
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if state.row is None:
                self.activate_option(self._focus_index)
            else:
                self.run_list_action(state.row, state.action)
        elif state.row is not None:
            for index, action in enumerate(state.spec.actions):
                if action.key == key:
                    self.run_list_action(state.row, index)
                    break
        return True

    def _list_help(self) -> tuple[ModalHelpSection, ...]:
        state = self._list_state
        assert state is not None
        spec = state.spec
        keys: list[tuple[str, str]] = []
        if spec.rows and spec.checklist:
            keys.append(("Up/Down", "move between rows and the buttons"))
            keys.append(("Space/Enter", "tick or untick the focused row"))
            keys.append(("Left/Right", "choose a button"))
            keys.append(("Enter", "press the focused button"))
        elif spec.rows and spec.actions:
            keys.append(("Up/Down", "move between rows and the buttons"))
            keys.append(("Left/Right", "choose a button"))
            keys.append(("Enter", "press the focused button"))
            keys.extend(
                (action.key_name, action.label.rstrip("…").lower())
                for action in spec.actions
                if action.key_name is not None
            )
        else:
            keys.append(("Left/Right", "choose a button"))
            keys.append(("Enter", "press the focused button"))
        keys.append(("Esc", "close"))
        return (
            ModalHelpSection(
                _help_title(spec.title), spec.help, keys=tuple(keys)
            ),
        )

    def _buttons_help(self, request: ModalRequest) -> tuple[ModalHelpSection, ...]:
        keys: list[tuple[str, str]] = []
        if len(request.options) > 1:
            keys.append(("Left/Right", "choose a button"))
        keys.append(("Enter", "press the focused button"))
        keys.append(("Esc", "cancel" if len(request.options) > 1 else "close"))
        title = _help_title((request.message or "").rstrip("?"))
        return (ModalHelpSection(title, request.help, keys=tuple(keys)),)

    def set_form_value(self, row: int, value: int) -> None:
        """Focus row ``row`` and choose option ``value``. In a text dialog the
        row is a field that is a choice."""
        text = self._text_state_or_none()
        if text is not None:
            self._choose_text_option(text, row, value)
            return
        state = self._form_state
        if state is None:
            return
        fields = state.visible_fields()
        if not 0 <= row < len(fields):
            return
        state.field_index = row
        field = fields[row]
        if field.locked:
            return
        state.values[field.id] = max(0, min(value, len(field.options) - 1))
        self._after_form_change(state, field.id)

    def step_form_value(self, row: int, delta: int) -> None:
        """Focus row ``row`` and step its option, stopping at either end."""
        state = self._form_state
        if state is None:
            return
        fields = state.visible_fields()
        if not 0 <= row < len(fields):
            return
        state.field_index = row
        field = fields[row]
        if field.locked:
            return
        state.values[field.id] = step_index(
            state.values[field.id], len(field.options), delta
        )
        self._after_form_change(state, field.id)

    def press_form_step(self, row: int, delta: int) -> None:
        """Pointer down on a stepper arrow: step once, then repeat while held."""
        self.step_form_value(row, delta)
        self._form_hold = _FormStepHold(row, delta, RepeatClock())

    def release_form_step(self) -> None:
        """Pointer up after ``press_form_step``."""
        self._form_hold = None

    def _stop_form_repeat(self) -> None:
        self._form_hold = None
        self._form_key_repeat.disarm()

    def open_form_choice(self, row: int) -> None:
        """Focus row ``row`` and open its option list, when it is a combo. In a
        text dialog the row is a field that is a choice."""
        text = self._text_state_or_none()
        if text is not None:
            self._open_text_choice(text, row)
            return
        state = self._form_state
        if state is None:
            return
        fields = state.visible_fields()
        if not 0 <= row < len(fields):
            return
        state.field_index = row
        field = fields[row]
        if _form_field_kind(field) is not ChoiceKind.COMBO:
            return
        self._form_choice = ChoiceListState(
            target=row,
            options=field.options,
            start=state.values[field.id],
            on_pick=lambda index: self.set_form_value(row, index),
        )

    def hover_form_choice(self, index: int) -> None:
        if self._form_choice is not None:
            self._form_choice.hover(index)

    def pick_form_choice(self, index: int) -> None:
        choice = self._form_choice
        if choice is None:
            return
        self._form_choice = None
        choice.pick(index)

    def close_form_choice(self) -> None:
        self._form_choice = None

    def help_sections(self) -> tuple[ModalHelpSection, ...]:
        """Help for the open dialog: a list's, a button dialog's when it has
        help, or a form's focused field, then the dialog and its keys. Empty
        when nothing open has help.
        """
        if self._list_state is not None and self._request is not None:
            return self._list_help()
        request = self._request
        if (
            request is not None
            and request.kind == ModalKind.CONFIRM
            and request.help
        ):
            return self._buttons_help(request)
        state = self._form_state
        if state is None or self._request is None:
            return ()
        spec = state.spec
        fields = state.visible_fields()
        if not spec.help and not any(
            field.help or field.option_help for field in fields
        ):
            return ()
        row = state.field_index
        sections: list[ModalHelpSection] = []
        if row is not None and 0 <= row < len(fields):
            field = fields[row]
            if field.help or field.option_help:
                sections.append(
                    ModalHelpSection(
                        _help_title(field.label),
                        field.help,
                        tuple(zip(field.options, field.option_help)),
                    )
                )
        confirm = spec.confirm_label.lower()
        keys: list[tuple[str, str]] = [
            ("Up/Down", "move between settings"),
            ("Left/Right", "change the setting"),
        ]
        if any(field.vertical for field in fields):
            keys[0] = ("Up/Down", "move between settings and options")
        if any(field.large_step > 1 for field in fields):
            keys.append(("PgUp/PgDn", "large step"))
        if any(_form_field_kind(field) is ChoiceKind.COMBO for field in fields):
            keys.append(("Space", "open the setting's list"))
        elif any(field.checkbox for field in fields):
            keys.append(("Space", "tick or untick"))
        keys.append(
            ("Enter", "press the focused button" if spec.destructive else confirm)
        )
        keys.append(("Esc", "cancel"))
        sections.append(
            ModalHelpSection(
                _help_title(spec.title.rstrip("?")), spec.help, keys=tuple(keys)
            )
        )
        return tuple(sections)

    def focus_form_row(self, row: int) -> None:
        state = self._form_state
        if state is not None and 0 <= row < len(state.visible_fields()):
            state.field_index = row

    def _after_form_change(self, state: FormState, field_id: str) -> None:
        on_change = state.spec.on_change
        if on_change is not None:
            on_change(field_id, state.values)
        state.refresh_info()
        visible = len(state.visible_fields())
        if state.field_index is not None and state.field_index >= visible:
            state.field_index = visible - 1 if visible else None
        state.scroll_to_field()

    def _move_form_focus(self, state: FormState, delta: int) -> None:
        """Walk the fields, then the button row as one stop, and wrap."""
        count = len(state.visible_fields())
        slots = count + 1
        position = count if state.field_index is None else state.field_index
        position = (position + delta) % slots
        state.field_index = None if position == count else position
        state.scroll_to_field()

    def _handle_form_keydown(self, event: pygame.event.Event) -> bool:
        state = self._form_state
        assert state is not None
        key = event.key
        self.enter_keyboard_modality()
        # Any key stops a held step; a step key re-arms it below.
        self._form_key_repeat.disarm()
        choice = self._form_choice
        if choice is not None:
            outcome = handle_choice_list_key(choice, key)
            if outcome in (ChoiceListKey.PICKED, ChoiceListKey.CLOSED):
                self._form_choice = None
            return True
        opens_list = key == pygame.K_SPACE or (
            key == pygame.K_DOWN and event.mod & pygame.KMOD_ALT
        )
        if opens_list and state.field_index is not None:
            if key == pygame.K_SPACE and self._flip_checkbox(state):
                return True
            self.open_form_choice(state.field_index)
            return True
        if key == pygame.K_ESCAPE:
            self.cancel()
        elif key == pygame.K_TAB:
            self._move_form_focus(state, -1 if event.mod & pygame.KMOD_SHIFT else 1)
        elif key in (pygame.K_UP, pygame.K_DOWN):
            delta = -1 if key == pygame.K_UP else 1
            if not self._step_vertical_field(state, delta):
                self._move_form_focus(state, delta)
        elif key in (pygame.K_LEFT, pygame.K_RIGHT) and state.field_index is None:
            delta = -1 if key == pygame.K_LEFT else 1
            self._focus_index = (self._focus_index + delta) % self._option_count()
        elif key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            if self._step_focused_field(key):
                self._form_key_repeat.on_keydown(
                    key,
                    event.mod,
                    on_repeat=lambda held, _mod: self._step_focused_field(held),
                )
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._activate_form(state)
        return True

    def _flip_checkbox(self, state: FormState) -> bool:
        """Space on a checkbox field: tick or untick it. False on any other field."""
        row = state.field_index
        if row is None:
            return False
        field = state.visible_fields()[row]
        if not field.checkbox:
            return False
        self.set_form_value(row, 1 - state.values[field.id])
        return True

    def _step_vertical_field(self, state: FormState, delta: int) -> bool:
        """Up/Down inside a vertical field: choose the next option.

        False at either end, so the key moves on to the next field.
        """
        row = state.field_index
        if row is None:
            return False
        field = state.visible_fields()[row]
        if not field.vertical:
            return False
        value = state.values[field.id]
        if not 0 <= value + delta < len(field.options):
            return False
        self.step_form_value(row, delta)
        return True

    def _step_focused_field(self, key: int) -> bool:
        """Step the focused field for an arrow or page key. False with no field."""
        state = self._form_state
        if state is None or state.field_index is None:
            return False
        if key in (pygame.K_LEFT, pygame.K_RIGHT):
            delta = -1 if key == pygame.K_LEFT else 1
        else:
            field = state.visible_fields()[state.field_index]
            delta = field.large_step if key == pygame.K_PAGEUP else -field.large_step
        self.step_form_value(state.field_index, delta)
        return True

    def _activate_form(self, state: FormState) -> None:
        """Enter runs the focused button.

        On a field it confirms. A destructive form moves to its buttons first,
        so Enter on a field can never delete anything.
        """
        if state.field_index is None:
            self.activate_option(self._focus_index)
        elif state.spec.destructive:
            state.field_index = None
        else:
            self.activate_option(0)

    def prompt_unsaved_quit(
        self,
        on_save: Callable[[], None],
        on_discard: Callable[[], None],
        on_cancel: Callable[[], None] | None = None,
    ) -> None:
        def on_cancel_action() -> None:
            if on_cancel is not None:
                on_cancel()

        self.prompt(
            ModalRequest(
                kind=ModalKind.UNSAVED_QUIT,
                message=_UNSAVED_QUIT_MESSAGE,
                options=[
                    ModalOption("Save", on_save, ButtonRole.PRIMARY),
                    ModalOption("Don't save", on_discard),
                    ModalOption("Cancel", on_cancel_action),
                ],
                on_dismiss=on_cancel,
            )
        )

    def hover_option(self, index: int) -> None:
        """Focus option ``index``, clamped into the option list."""
        if self._input_modality is InputModality.KEYBOARD:
            return
        self._focus_option(index)

    def _focus_option(self, index: int) -> None:
        count = self._option_count()
        if count <= 0:
            return
        self._focus_index = max(0, min(index, count - 1))

    def activate_option(self, index: int) -> None:
        """Activate option ``index``. Same path as Enter on that option."""
        if self._option_count() <= 0:
            return
        self._focus_option(index)
        self._activate_focused()

    def cancel(self) -> None:
        """Same as Esc. A PROGRESS modal without a Cancel button ignores it."""
        request = self._request
        if request is None:
            return
        if request.kind == ModalKind.PROGRESS and not request.options:
            return
        if request.kind == ModalKind.TEXT:
            state = self._text_state
            if state is None:
                return
            if state.editing:
                state.draft = state.initial
                state.caret_index = len(state.initial)
                state.anchor_index = None
                state.error = None
                self._leave_text_edit(state)
                return
            self._dismiss_text(invoke_cancel=True)
            return
        self._dismiss()

    def focus_text_field(
        self, caret_index: int, *, extend: bool = False, field: int | None = None
    ) -> None:
        """TEXT only. Enter edit mode and place the caret. Does not clear an error.

        *extend* (Shift+click, or a drag) keeps the selection's other end.
        *field* is the field to edit, by default the one last edited.
        """
        state = self._text_state_or_none()
        if state is None:
            return
        if self._go_to_field(state, field):
            extend = False
        self._begin_field_edit(state, caret_index, extend=extend)

    def _go_to_field(self, state: TextModalState, field: int | None) -> bool:
        """Make *field* the one typing goes to. True when it was another."""
        if field in (None, state.field_index) or field not in range(len(state.fields)):
            return False
        self._text_key_repeat.disarm()
        state.field_index = field
        return True

    def select_text_word(self, index: int, *, field: int | None = None) -> None:
        """TEXT only. Edit the field with the word at *index* selected."""
        state = self._text_state_or_none()
        if state is None:
            return
        self._go_to_field(state, field)
        self._begin_field_edit(state)
        start, end = word_bounds(state.draft, index)
        select_range(state, start, end)

    def activate_text_button(self, index: int) -> None:
        """TEXT only. ``0`` confirms (with validation); ``1`` cancels.

        A click while the field is editing does both in that one call:
        confirm commits the draft, cancel discards it.
        """
        state = self._text_state_or_none()
        if state is None:
            return
        if index == 0:
            self._confirm_text(state)
        elif index == 1:
            self._dismiss_text(invoke_cancel=True)

    def hover_text_button(self, index: int) -> None:
        """TEXT only. Leave edit mode and focus button ``index`` (clamped to 0 or 1)."""
        if self._input_modality is InputModality.KEYBOARD:
            return
        state = self._text_state_or_none()
        if state is None:
            return
        if state.editing:
            self.stop_text_input()
            state.editing = False
        state.focus_region = TextFocusRegion.BUTTONS
        state.button_index = max(0, min(index, 1))

    def hover_text_field(self, field: int | None = None) -> None:
        """TEXT only. Focus the field without entering edit mode.

        Already editing stays editing.
        """
        if self._input_modality is InputModality.KEYBOARD:
            return
        state = self._text_state_or_none()
        if state is None or state.editing:
            return
        self._go_to_field(state, field)
        state.focus_region = TextFocusRegion.FIELD

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        """Return True when the event is consumed (including while blocking)."""
        if not self.active or event.type != pygame.KEYDOWN:
            return False

        request = self._request
        assert request is not None
        if request.kind == ModalKind.PROGRESS and not request.options:
            return True
        if request.kind == ModalKind.TEXT:
            return self._handle_text_keydown(event)
        if request.kind == ModalKind.FORM:
            return self._handle_form_keydown(event)
        if request.kind == ModalKind.LIST:
            return self._handle_list_keydown(event)

        if event.key == pygame.K_ESCAPE:
            self.cancel()
            return True

        option_count = len(request.options)
        if option_count == 0:
            return True
        if event.key in (pygame.K_UP, pygame.K_LEFT):
            self.enter_keyboard_modality()
            self._focus_index = (self._focus_index - 1) % option_count
            return True
        if event.key in (pygame.K_DOWN, pygame.K_RIGHT):
            self.enter_keyboard_modality()
            self._focus_index = (self._focus_index + 1) % option_count
            return True

        if event.key == pygame.K_RETURN:
            self.activate_option(self._focus_index)
            return True

        return True

    def handle_keyup(self, event: pygame.event.Event) -> bool:
        """Return True when a TEXT or FORM modal consumed the event."""
        if event.type != pygame.KEYUP or self._request is None:
            return False
        if self._request.kind == ModalKind.FORM:
            self._form_key_repeat.on_keyup(event.key)
            return True
        if self._request.kind != ModalKind.TEXT:
            return False
        self._text_key_repeat.on_keyup(event.key)
        return True

    def tick(self, dt_sec: float) -> None:
        self._text_key_repeat.tick(dt_sec)
        self._form_key_repeat.tick(dt_sec)
        hold = self._form_hold
        if hold is not None:
            for _ in range(hold.clock.tick(dt_sec)):
                self.step_form_value(hold.row, hold.delta)
        state = self._text_state
        if state is None or not state.editing:
            return
        state.caret_blink_sec += dt_sec

    def handle_text_input(self, text: str) -> bool:
        if not self.active or self._request is None:
            return False
        if self._request.kind != ModalKind.TEXT:
            return False
        state = self._text_state
        if state is None or not state.editing:
            return False
        if not text or (state.single_line and "\n" in text):
            return True
        insert_text_at_caret(state, text)
        return True

    def _handle_text_keydown(self, event: pygame.event.Event) -> bool:
        state = self._text_state
        if state is None:
            return True
        choice = self._form_choice
        if choice is not None:
            outcome = handle_choice_list_key(choice, event.key)
            if outcome in (ChoiceListKey.PICKED, ChoiceListKey.CLOSED):
                self._form_choice = None
            return True
        if event.key == pygame.K_TAB:
            self.enter_keyboard_modality()
            self._step_text_focus(state, -1 if mod_shift(event.mod) else 1, edit=True)
            return True
        if state.editing:
            return self._handle_text_edit_keydown(event, state)
        return self._handle_text_navigate_keydown(event, state)

    def _step_text_focus(
        self, state: TextModalState, delta: int, *, edit: bool = False
    ) -> None:
        """Move between the fields and the buttons, round
        from either end. With *edit* a field reached takes typing at once."""
        stops: list[tuple[TextFocusRegion, int]] = [
            (TextFocusRegion.FIELD, index) for index in range(len(state.fields))
        ]
        stops.append((TextFocusRegion.BUTTONS, 0))
        here = (
            state.focus_region,
            state.field_index if state.focus_region is TextFocusRegion.FIELD else 0,
        )
        region, index = stops[(stops.index(here) + delta) % len(stops)]
        if region is TextFocusRegion.FIELD:
            state.field_index = index
            if edit:
                self._text_key_repeat.disarm()
                self._begin_field_edit(state)
                return
        self._leave_text_edit(state, focus_region=region)

    def _handle_text_edit_keydown(
        self,
        event: pygame.event.Event,
        state: TextModalState,
    ) -> bool:
        if event.key == pygame.K_ESCAPE:
            self.cancel()
            return True
        if apply_text_shortcut(state, event.key, event.mod):
            return True
        if event.key == pygame.K_RETURN:
            if mod_shift(event.mod):
                if not state.single_line:
                    insert_text_at_caret(state, "\n")
                return True
            following = state.next_field()
            if following is not None:
                state.field_index = following
                self._begin_field_edit(state)
                return True
            if self._show_text_validation_error(state):
                return True
            self._leave_text_edit(
                state, focus_region=TextFocusRegion.BUTTONS
            )
            return True
        if event.key in TEXT_EDIT_KEYS:
            apply_text_edit_key(state, event.key, self._text_field_wrap, mod=event.mod)
            self._text_key_repeat.on_keydown(
                event.key,
                event.mod,
                on_repeat=self._repeat_text_edit_key,
            )
            return True
        return True

    def _repeat_text_edit_key(self, key: int, mod: int) -> None:
        state = self._text_state
        if state is None or not state.editing:
            return
        apply_text_edit_key(state, key, self._text_field_wrap, mod=mod)

    def _handle_text_navigate_keydown(
        self,
        event: pygame.event.Event,
        state: TextModalState,
    ) -> bool:
        if event.key == pygame.K_ESCAPE:
            self.cancel()
            return True
        if event.key in (pygame.K_UP, pygame.K_DOWN):
            self.enter_keyboard_modality()
            self._step_text_focus(state, -1 if event.key == pygame.K_UP else 1)
            return True
        if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.enter_keyboard_modality()
            delta = -1 if event.key == pygame.K_LEFT else 1
            if state.focus_region == TextFocusRegion.BUTTONS:
                state.button_index = (state.button_index + delta) % 2
            elif state.options:
                at = choice_index(state.options, state.draft)
                self._choose_text_option(state, state.field_index, at + delta)
            return True
        if (
            event.key == pygame.K_SPACE
            and state.focus_region == TextFocusRegion.FIELD
            and state.options
        ):
            self.enter_keyboard_modality()
            self._open_text_choice(state, state.field_index)
            return True
        if event.key == pygame.K_RETURN:
            if state.focus_region == TextFocusRegion.FIELD and state.options:
                self._leave_text_edit(state, focus_region=TextFocusRegion.BUTTONS)
                return True
            if state.focus_region == TextFocusRegion.FIELD:
                self.focus_text_field(state.caret_index)
                return True
            self.activate_text_button(state.button_index)
            return True
        return True

    def _choose_text_option(
        self, state: TextModalState, index: int, value: int
    ) -> None:
        """Focus the choice at *index* and choose option *value*, stopping at
        either end. Text that follows it and was not typed changes with it."""
        self._go_to_field(state, index)
        self._leave_text_edit(state)
        options = state.options
        if not options:
            return
        state.draft = options[max(0, min(value, len(options) - 1))]
        state.error = None
        answer = state.answer
        for field in state.fields:
            if field.spec.follow is None:
                continue
            untouched = field.draft in ("", field.initial)
            field.initial = field.spec.follow(answer)
            if untouched:
                field.draft = field.initial
                field.caret_index = len(field.draft)
                field.anchor_index = 0 if field.draft else None

    def _open_text_choice(self, state: TextModalState, index: int) -> None:
        """Focus the choice at *index* and open its list, when it is a combo."""
        self._go_to_field(state, index)
        self._leave_text_edit(state)
        options = state.options
        if not options or choice_kind(len(options)) is not ChoiceKind.COMBO:
            return
        self._form_choice = ChoiceListState(
            target=index,
            options=options,
            start=choice_index(options, state.draft),
            on_pick=lambda value: self._choose_text_option(state, index, value),
        )

    def _confirm_text(self, state: TextModalState) -> None:
        if self._show_text_validation_error(state):
            return
        on_confirm = state.on_confirm
        answer = state.answer
        self._dismiss_text(invoke_cancel=False)
        on_confirm(answer)

    def _show_text_validation_error(self, state: TextModalState) -> bool:
        if state.validate is None:
            return False
        error = state.validate(state.answer)
        if error is None:
            return False
        state.error = error
        self._begin_field_edit(state)
        return True

    def _option_count(self) -> int:
        request = self._request
        if request is None or request.kind == ModalKind.TEXT:
            return 0
        return len(request.options)

    def _text_state_or_none(self) -> TextModalState | None:
        if self._request is None or self._request.kind != ModalKind.TEXT:
            return None
        return self._text_state

    def _begin_field_edit(
        self,
        state: TextModalState,
        caret_index: int | None = None,
        *,
        extend: bool = False,
    ) -> None:
        """Type in the current field. One that is a choice only takes focus."""
        if state.options:
            self._leave_text_edit(state)
            return
        if not state.editing:
            extend = False
        state.editing = True
        state.focus_region = TextFocusRegion.FIELD
        if caret_index is not None:
            set_caret(state, caret_index, extend=extend)
        reset_caret_blink(state)
        self.start_text_input()

    def _leave_text_edit(
        self,
        state: TextModalState,
        *,
        focus_region: TextFocusRegion = TextFocusRegion.FIELD,
    ) -> None:
        self.stop_text_input()
        state.editing = False
        state.focus_region = focus_region
        if focus_region == TextFocusRegion.BUTTONS:
            state.button_index = 0

    def start_text_input(self) -> None:
        if self._text_input_started:
            return
        self._text_input_started = True
        if self._on_start_text_input is not None:
            self._on_start_text_input()

    def stop_text_input(self) -> None:
        self._text_key_repeat.disarm()
        if not self._text_input_started:
            return
        self._text_input_started = False
        if self._on_stop_text_input is not None:
            self._on_stop_text_input()

    def _dismiss_text(self, *, invoke_cancel: bool) -> None:
        self.stop_text_input()
        state = self._text_state
        self._text_state = None
        self._form_choice = None
        self._request = None
        self._focus_index = 0
        if invoke_cancel and state is not None and state.on_cancel is not None:
            state.on_cancel()

    def _dismiss(self) -> None:
        self.stop_text_input()
        request = self._request
        self._request = None
        self._text_state = None
        self._form_state = None
        self._form_choice = None
        self._list_state = None
        self._stop_form_repeat()
        self._focus_index = 0
        if request is not None and request.on_dismiss is not None:
            request.on_dismiss()

    def _activate_focused(self) -> None:
        request = self._request
        if request is None:
            return
        focus_index = self._focus_index
        self._close_silently()
        request.options[focus_index].action()

    def _close_silently(self) -> None:
        """Close without running ``on_dismiss``: an answer was chosen."""
        self.stop_text_input()
        self._request = None
        self._text_state = None
        self._form_state = None
        self._form_choice = None
        self._list_state = None
        self._stop_form_repeat()
        self._focus_index = 0
