"""Ask what a song is split into: the full mix alone, 4 stems, or 6.

Used for a new project (on the loading window, before the split), by
Project > Separate stems (in the live session), and when the user picks a stem
the project does not have yet.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.stems import (
    FULL_MIX_ONLY,
    NEW_PROJECT_STEM_COUNT,
    SPLIT_COUNTS,
    STEM_COUNTS,
    StemCount,
    StemSource,
    project_stem_count,
    split_count_for,
    stem_control_label,
)
from cleave.viz.modal import (
    ButtonRole,
    InfoTable,
    ModalHost,
    ModalLabeledLine,
    ModalOption,
)

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

NEW_PROJECT_STEMS_TITLE = "Split the song into stems?"
SEPARATE_TITLE = "Separate stems"
RESEPARATE_TITLE = "Re-separate stems"
SEPARATE_LABEL = "Separate"
DOWNLOAD_AND_SEPARATE_LABEL = "Download and separate"
NEW_PROJECT_BODY = (
    "With stems, one visualizer can follow the drums and another the vocals.\n"
    "\n"
    "Not sure? Choose Full mix. You can split the song later."
)
_TABLE_COLUMNS = ("visualizers can follow", "set-up time")
_COUNT_ROWS: dict[StemCount, tuple[str, str]] = {
    0: ("full mix only", "quick"),
    4: ("full mix + drums, bass, vocals, other", "a few minutes"),
    6: ("full mix + drums, bass, vocals, guitar, piano, other", "a few minutes"),
}
# The model each split downloads, by its name in File > Download packages.
_MODEL_LINES: dict[StemCount, str] = {
    4: "Demucs, the model that separates songs",
    6: "Demucs 6-stem, a separate model that adds guitar and piano",
}
SEPARATE_BODY = (
    "Splits the song into parts your visualizers can follow. Your visualizers "
    "stay on the full mix until you pick a stem for them."
)
RESEPARATE_BODY = (
    "Splits the song again and re-extracts its signals. Going from 6 stems "
    "to 4 moves guitar and piano visualizers to other and clears their effects."
)


def split_label(count: StemCount, *, current: StemCount | None = None) -> str:
    label = "Full mix" if count == FULL_MIX_ONLY else f"{count} stems"
    return f"{label} (current)" if count == current else label


def prompt_new_project(
    host: ModalHost,
    on_pick: Callable[[StemCount], None],
    on_cancel: Callable[[], None] | None = None,
    *,
    default: StemCount = NEW_PROJECT_STEM_COUNT,
) -> None:
    """One button per :data:`STEM_COUNTS`, then Cancel, starting on *default*."""
    _prompt_counts(
        host,
        NEW_PROJECT_STEMS_TITLE,
        STEM_COUNTS,
        default,
        on_pick,
        on_cancel,
        body=NEW_PROJECT_BODY,
    )


def prompt_split(
    host: ModalHost,
    on_pick: Callable[[StemCount], None],
    *,
    current: StemCount,
) -> None:
    """Ask how to split an open project that has *current* stems.

    Focus starts on the first split that differs from *current*.
    """
    separated = current != FULL_MIX_ONLY
    _prompt_counts(
        host,
        RESEPARATE_TITLE if separated else SEPARATE_TITLE,
        SPLIT_COUNTS,
        next(count for count in SPLIT_COUNTS if count != current),
        on_pick,
        None,
        current=current,
        body=RESEPARATE_BODY if separated else SEPARATE_BODY,
    )


def _prompt_counts(
    host: ModalHost,
    title: str,
    counts: tuple[StemCount, ...],
    focus: StemCount,
    on_pick: Callable[[StemCount], None],
    on_cancel: Callable[[], None] | None,
    *,
    body: str,
    current: StemCount | None = None,
) -> None:
    def pick(choice: StemCount) -> Callable[[], None]:
        return lambda: on_pick(choice)

    def cancel() -> None:
        if on_cancel is not None:
            on_cancel()

    options = [
        ModalOption(
            split_label(choice, current=current),
            pick(choice),
            ButtonRole.PRIMARY if choice == focus else ButtonRole.PLAIN,
        )
        for choice in counts
    ]
    options.append(ModalOption("Cancel", cancel))
    host.prompt_buttons(
        title,
        options,
        on_dismiss=on_cancel,
        initial_focus_index=counts.index(focus),
        body=body,
        table=InfoTable(
            rows=tuple((split_label(count), _COUNT_ROWS[count]) for count in counts),
            columns=_TABLE_COLUMNS,
        ),
    )


def unseparated_stem_label(stem: StemSource) -> str:
    """How a stem list shows a stem the project would have to separate to get."""
    return f"{stem_control_label(stem)} (separate…)"


def missing_split_download_mb(count: StemCount) -> int | None:
    """The size of the Demucs model a *count* split has to download first.

    None when it is already here, or when there is no telling.
    """
    from cleave.model_weights import (
        demucs_model_for,
        demucs_weight_spec,
        missing_weight_files,
    )

    model = demucs_model_for(count)
    if model is None:
        return None
    try:
        spec = demucs_weight_spec(model)
        return spec.size_mb if missing_weight_files(spec) else None
    except (ImportError, OSError, ValueError):
        return None


def prompt_separate_for(
    controls: TuningControls,
    stem: StemSource,
    slot: Callable[[], str | None],
) -> None:
    """Offer the split that gets the open project *stem*, for a visualizer.

    *slot* runs once the user agrees, and returns the visualizer to drive from
    the stem when the project reopens. Nothing changes if they cancel.
    """
    from cleave.viz.commands import command_by_id, command_context

    project_dir = controls.project_dir
    context = command_context(controls)
    if project_dir is None or not command_by_id("project.separate").enabled(context):
        controls.show_notification(
            "Wait for the render to finish, then separate the song"
            if context.render_busy
            else "Stem separation is not installed"
        )
        return
    count = split_count_for(stem)
    current = project_stem_count(project_dir)
    download_mb = missing_split_download_mb(count)

    def separate() -> None:
        controls.stop_take()
        target = slot()
        if target is not None:
            controls.project_switch.request_reseparate(
                project_dir, count, stem_pick=(target, stem)
            )

    lines = []
    if download_mb is not None:
        lines.append(
            ModalLabeledLine(
                "Download", f"{_MODEL_LINES[count]} (~{download_mb} MB)"
            )
        )
    parts = "drums, bass, vocals, and other"
    if count == 6:
        parts = "drums, bass, vocals, guitar, piano, and other"
    body = (
        f"To follow the {stem_control_label(stem)}, Cleave has to separate the "
        f"song into {count} stems: {parts}. This can take a few minutes. The "
        "project closes, then opens again when it is done."
    )
    if current != FULL_MIX_ONLY:
        body += (
            f" The new stems replace the {current} you have, so clips that "
            "follow a stem may move a little."
        )
    controls.modal_host.prompt_buttons(
        "Separate this song into stems?",
        [
            ModalOption(
                SEPARATE_LABEL if download_mb is None else DOWNLOAD_AND_SEPARATE_LABEL,
                separate,
                ButtonRole.PRIMARY,
            ),
            ModalOption("Cancel", lambda: None),
        ],
        labeled_lines=lines,
        body=body,
    )
