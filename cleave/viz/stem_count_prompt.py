"""Ask how many stems to split a song into: 4 or 6.

Used for a new project (on the loading window, before the split) and by
Project > Re-separate stems (in the live session).
"""

from __future__ import annotations

from collections.abc import Callable
from cleave.stems import DEFAULT_STEM_COUNT, STEM_COUNTS, StemCount
from cleave.viz.modal import ButtonRole, ModalHost, ModalOption

NEW_PROJECT_STEMS_TITLE = "Split into how many stems?"
RESEPARATE_TITLE = "Re-separate stems"
STEM_COUNT_BODY = (
    "4 stems: drums, bass, vocals, other.\n"
    "6 stems: adds guitar and piano; piano separates less cleanly than the others."
)
RESEPARATE_BODY = (
    "Splits the song again and re-extracts its signals. Going from 6 stems "
    "to 4 moves guitar and piano visualizers to other and clears their effects."
)


def split_label(count: StemCount, *, current: StemCount | None = None) -> str:
    label = f"{count} stems"
    return f"{label} (current)" if count == current else label


def prompt_split(
    host: ModalHost,
    title: str,
    on_pick: Callable[[StemCount], None],
    on_cancel: Callable[[], None] | None = None,
    *,
    current: StemCount | None = None,
    default: StemCount = DEFAULT_STEM_COUNT,
    body: str = STEM_COUNT_BODY,
) -> None:
    """One button per :data:`STEM_COUNTS`, then Cancel.

    Focus starts on *default* for a new project, or on the first choice that
    differs from *current* when it is given.
    """
    if current is None:
        focus = default
    else:
        focus = next(c for c in STEM_COUNTS if c != current)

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
        for choice in STEM_COUNTS
    ]
    options.append(ModalOption("Cancel", cancel))
    host.prompt_buttons(
        title,
        options,
        on_dismiss=on_cancel,
        initial_focus_index=STEM_COUNTS.index(focus),
        body=body,
    )
