"""The preset browser: keys, the filter field, live preview, keep or revert.

Opening takes a snapshot of the layer's browse position. Moving the selection
onto a preset plays it on the layer after :data:`PREVIEW_DELAY_SEC`, through
the same path as stepping the preset row. Enter keeps the preset; Esc puts the
snapshot back, and sets preset switching going again if the preview stopped it.
The bar under the list (:class:`BrowserStatus`) names the layer, what it has,
and what is on trial; its buttons keep the preset on trial or cancel. Its Solo
button, or S, shows the layer on its own until the browser closes. Opened to replace a preset list entry, it starts in that
entry's folder, and Enter also puts the chosen preset in the entry's place.
Opened from the preset library (:meth:`PresetBrowserControls.open_library`) it
has no layer: presets play alone on a borrowed one, whose session state never
changes, and keeping one asks which layer gets it.
Inside Favourites, the New tag… row, F2 (rename) and Delete on a tag folder
hand off to :class:`FolderActions`.

Listings build on a worker thread so the panel can show its spinner while a
large folder or a library-wide search is read. One listing runs at a time;
while it does, newer requests (each letter typed into the filter) wait, and
only the newest is built next.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import pygame

from cleave.layer_names import visualizer_tag
from cleave.preset_library import (
    PresetCollection,
    PresetLibrary,
    marker_tooltip,
)
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.key_repeat import (
    KeyRepeatController,
    layer_number_index,
    mod_alt,
    mod_ctrl,
)
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.strip_rows import row_name
from cleave.viz.preset_browser import (
    BrowserAction,
    BrowserOutcome,
    BrowserRow,
    BrowserRowKind,
    BrowserStatus,
    BrowserViewState,
    ListingRequest,
    PresetBrowser,
)
from cleave.viz.preset_browser_surface import BrowserPointerIntent, BrowserPointerKind
from cleave.viz.preset_list_controls import PresetListController
from cleave.viz.session import BrowseSnapshot, LayerAudition, TuningSession
from cleave.viz.user_presets import preview_anchor

PREVIEW_DELAY_SEC = 0.15

# What the status bar calls a layer's preset while its preset list plays.
SCHEDULE_LABEL = "preset list, switching"

LIBRARY_TITLE = "Browse library"

_KEY_ACTIONS: dict[int, BrowserAction] = {
    pygame.K_UP: BrowserAction.MOVE_UP,
    pygame.K_DOWN: BrowserAction.MOVE_DOWN,
    pygame.K_PAGEUP: BrowserAction.PAGE_UP,
    pygame.K_PAGEDOWN: BrowserAction.PAGE_DOWN,
    pygame.K_HOME: BrowserAction.HOME,
    pygame.K_END: BrowserAction.END,
    pygame.K_RETURN: BrowserAction.OPEN,
    pygame.K_KP_ENTER: BrowserAction.OPEN,
    pygame.K_RIGHT: BrowserAction.ENTER_FOLDER,
    pygame.K_LEFT: BrowserAction.PARENT,
    pygame.K_BACKSPACE: BrowserAction.BACKSPACE,
    pygame.K_ESCAPE: BrowserAction.CANCEL,
    pygame.K_F2: BrowserAction.RENAME,
    pygame.K_DELETE: BrowserAction.DELETE,
}
_REPEAT_ACTIONS = frozenset(
    {
        BrowserAction.MOVE_UP,
        BrowserAction.MOVE_DOWN,
        BrowserAction.PAGE_UP,
        BrowserAction.PAGE_DOWN,
    }
)
_EDIT_KEYS = frozenset(
    {
        pygame.K_BACKSPACE,
        pygame.K_DELETE,
        pygame.K_LEFT,
        pygame.K_RIGHT,
        pygame.K_HOME,
        pygame.K_END,
    }
)
_FUNCTION_KEYS = frozenset(
    getattr(pygame, f"K_F{number}") for number in range(1, 16)
)
# Global keys the browser leaves alone while the filter is not being edited.
_GLOBAL_KEYS = frozenset({pygame.K_SPACE, pygame.K_h, pygame.K_r})


def browser_action_for(key: int) -> BrowserAction | None:
    return _KEY_ACTIONS.get(key)


def _word_edit_key(event: pygame.event.Event) -> bool:
    """Ctrl with a caret or delete key: a word move or delete in the filter."""
    return (
        mod_ctrl(event.mod)
        and not mod_alt(event.mod)
        and event.key in _EDIT_KEYS
    )


def _passes_through(
    event: pygame.event.Event, *, editing: bool, recording: bool
) -> bool:
    """Keys the browser leaves to the editor: shortcuts, F-keys, Space, H, R,
    and during a take the layer numbers. Typing in the filter keeps Space and the
    numbers, even with Ctrl, which would act on the take."""
    number = layer_number_index(event.key) is not None
    if editing and (number or event.key == pygame.K_SPACE):
        return False
    if mod_ctrl(event.mod) or mod_alt(event.mod):
        return True
    if event.key in _FUNCTION_KEYS and event.key not in _KEY_ACTIONS:
        return True
    return not editing and (
        event.key in _GLOBAL_KEYS or (number and recording)
    )


class _ListingJob:
    """One listing built on a worker thread."""

    def __init__(self, browser: PresetBrowser, request: ListingRequest) -> None:
        self.browser = browser
        self.request = request
        self.rows: tuple[BrowserRow, ...] = ()
        self.done = threading.Event()
        threading.Thread(
            target=self._run, name="preset-browser-listing", daemon=True
        ).start()

    def _run(self) -> None:
        try:
            self.rows = self.browser.build(self.request)
        except Exception as exc:  # noqa: BLE001 - shown in the list, not raised
            self.rows = (
                BrowserRow(BrowserRowKind.NOTE, f"Could not list presets: {exc}"),
            )
        finally:
            self.done.set()


@dataclass(frozen=True)
class FolderActions:
    """What the browser's tag and blacklist folder rows and keys run: each opens a dialog."""

    new_tag: Callable[[], None]
    rename_tag: Callable[[str], None]
    delete_tag: Callable[[str], None]
    restore_blacklist: Callable[[PresetCollection], None] | None = None
    """Restore every preset in a curation reason folder (Delete on its row)."""


class PresetBrowserControls:
    """Owns the open browser, its snapshot, listings, and the pending preview."""

    def __init__(
        self,
        session: TuningSession,
        preset_root: Path,
        library: PresetLibrary,
        layer_mutations: LayerMutations,
        *,
        preset_list: PresetListController | None = None,
        start_text_input: Callable[[], None],
        stop_text_input: Callable[[], None],
        text_input_shared: Callable[[], bool],
        folder_actions: FolderActions | None = None,
        choose_layer: Callable[[Path], None] | None = None,
        synchronous: bool = False,
    ) -> None:
        self._session = session
        self._preset_root = preset_root
        self._library = library
        self._mutations = layer_mutations
        self._preset_list = preset_list
        self._start_text_input = start_text_input
        self._stop_text_input = stop_text_input
        self._text_input_shared = text_input_shared
        self._folder_actions = folder_actions
        # Asks which layer gets a preset kept with no layer; calls ``use_on``.
        self._choose_layer = choose_layer
        self._synchronous = synchronous
        self._repeat = KeyRepeatController()
        self._browser: PresetBrowser | None = None
        # The layer browsed, or None while closed or open on the library.
        self._slot: str | None = None
        # The live layer that plays presets while there is no layer.
        self._borrowed: str | None = None
        # The preset list entry Enter replaces, or None for a plain browse.
        self._replace_index: int | None = None
        self._on_choose: Callable[[Path], None] | None = None
        self._snapshot: BrowseSnapshot | None = None
        self._shown: Path | None = None
        self._shown_collection: PresetCollection | None = None
        self._pending: Path | None = None
        self._pending_sec = 0.0
        self._previewed = False
        # What the layer (or list entry) has, to compare a preview with. The
        # path is None while preset switching runs: the list is what it has.
        self._current: Path | None = None
        self._current_name = SCHEDULE_LABEL
        # Preset switching was running on opening, so Cancel resumes it.
        self._was_switching = False
        self._for_clip = False
        self._revision = -1
        self._jobs: list[_ListingJob] = []
        self._text_input_on = False

    # -- state -------------------------------------------------------------

    @property
    def active(self) -> bool:
        return self._browser is not None

    @property
    def slot(self) -> str | None:
        return self._slot

    @property
    def replace_index(self) -> int | None:
        return self._replace_index

    @property
    def key_repeat_armed(self) -> bool:
        return self._repeat.is_armed

    @property
    def browser(self) -> PresetBrowser | None:
        return self._browser

    def view_state(self) -> BrowserViewState | None:
        if self._browser is None:
            return None
        return replace(self._browser.view_state(), status=self._status())

    def _trying(self) -> Path | None:
        """The preset on trial: playing, or about to, and not what the layer has."""
        path = self._pending or (self._shown if self._previewed else None)
        return None if path == self._current else path

    def _status(self) -> BrowserStatus | None:
        slot = self._slot
        if slot is None:
            trying = self._trying()
            return BrowserStatus(
                layer=None,
                layer_index=None,
                current=None,
                trying=None if trying is None else trying.stem,
                use_label="Use on visualizer…",
                use_tooltip="Choose a visualizer for this preset (Enter)",
            )
        if slot not in self._session.layers or slot not in self._session.layer_z_order:
            return None
        index = self._session.layer_z_order.index(slot)
        use_label, use_tooltip = self._use_button(slot, index + 1)
        trying = self._trying()
        return BrowserStatus(
            layer=row_name(self._session, slot),
            layer_index=index,
            current=self._current_name,
            trying=None if trying is None else trying.stem,
            use_label=use_label,
            use_tooltip=use_tooltip,
            current_path=self._current,
            solo=self.soloed if self._can_solo() else None,
        )

    @property
    def soloed(self) -> bool:
        """The browser shows its layer on its own."""
        return self._session.audition is not None

    def _can_solo(self) -> bool:
        """Preset curation already shows one layer."""
        return self._slot is not None and not is_preset_curation_mode(
            self._session.settings.editor_mode
        )

    def toggle_solo(self) -> None:
        """Show the browser's layer on its own, or in the mix again."""
        if self._slot is None or not self._can_solo():
            return
        self._mutations.set_audition(
            None if self.soloed else LayerAudition(self._slot)
        )

    def _use_button(self, slot: str, number: int) -> tuple[str, str]:
        """The main button's label and tooltip: what keeping a preset does here."""
        if self._for_clip:
            return "Use on this clip", "Give the clip this preset and close (Enter)"
        if self._replace_index is not None:
            return (
                f"Replace list preset {self._replace_index + 1}",
                "Put this preset in the list entry's place and close (Enter)",
            )
        if self._session.layers[slot].plays_list:
            return (
                f"Preview on {visualizer_tag(number)}",
                "Close and keep previewing this preset (Enter). The preset list "
                "is unchanged, and Resume switching goes back to it",
            )
        return f"Use on {visualizer_tag(number)}", "Keep this preset on the visualizer and close (Enter)"

    def _marker(self, slot: str | None) -> Callable[[Path], str]:
        def marker(path: Path) -> str:
            layer = None if slot is None else self._session.layers.get(slot)
            in_list = (
                layer is not None
                and not is_preset_curation_mode(self._session.settings.editor_mode)
                and any(
                    path.name in (entry.file.name, entry.display_name)
                    for entry in layer.preset_list
                )
            )
            return self._library.marker(path, in_preset_list=in_list).strip()

        return marker

    def marker_tooltip(self, path: Path, token: str) -> str | None:
        """Hover text for one of *path*'s marker tokens, as in the inspector."""
        return marker_tooltip(
            token,
            tags=self._library.tags_of(path),
            blacklist=self._library.blacklist_reason(path),
        )

    # -- open / close ------------------------------------------------------

    def open(
        self,
        slot: str,
        *,
        replace_index: int | None = None,
        on_choose: Callable[[Path], None] | None = None,
        collection: PresetCollection | None = None,
        for_clip: bool = False,
    ) -> None:
        """Browse *slot*'s presets from the folder or collection it is on.

        With *replace_index*, start at that preset list entry's folder, and
        Enter replaces the entry with the chosen preset. *on_choose* runs with
        the preset Enter keeps, and then no entry is replaced. *collection* starts in that collection instead.
        *for_clip* words the browser for the selected timeline clip.
        """
        if slot not in self._session.layers:
            return
        if self._browser is not None:
            self.cancel()
        layer = self._session.layers[slot]
        playlist = layer.playlist
        task = "Clip preset" if for_clip else "Browse presets"
        folder = playlist.current_dir
        select = playlist.current
        if collection is None:
            collection = playlist.collection
        elif collection != playlist.collection:
            select = None
        if replace_index is not None:
            if not 0 <= replace_index < len(layer.preset_list):
                return
            anchor = preview_anchor(layer.preset_list[replace_index])
            if not for_clip:
                task = f"Replace list preset {replace_index + 1}"
            folder, collection, select = anchor.parent, None, anchor
        self._browser = PresetBrowser(
            preset_root=self._preset_root,
            catalog=playlist.catalog,
            title=f"{row_name(self._session, slot)} > {task}",
            folder=folder,
            collection=collection,
            select=select,
            marker=self._marker(slot),
            synchronous=self._synchronous,
            blacklist_folder=is_preset_curation_mode(self._session.settings.editor_mode),
        )
        self._slot = slot
        self._replace_index = replace_index
        self._on_choose = on_choose
        self._snapshot = self._mutations.browse_snapshot(slot)
        self._for_clip = for_clip
        self._was_switching = layer.plays_list and not self._previewing(slot)
        if replace_index is not None:
            self._current = select
            self._current_name = Path(layer.preset_list[replace_index].display_name).stem
        elif self._was_switching:
            self._current = None
            self._current_name = SCHEDULE_LABEL
        else:
            self._current = playlist.current
            self._current_name = "none" if self._current is None else self._current.stem
        self._shown = playlist.current
        self._pending = None
        self._pending_sec = 0.0
        self._previewed = False
        self._revision = self._library.revision
        self._repeat.disarm()
        self._pump()

    def open_library(self, collection: PresetCollection) -> None:
        """Browse *collection* with no layer chosen."""
        if self._browser is not None:
            self.cancel()
        self._browser = PresetBrowser(
            preset_root=self._preset_root,
            catalog=self._library,
            title=LIBRARY_TITLE,
            folder=self._preset_root,
            collection=collection,
            select=None,
            marker=self._marker(None),
            synchronous=self._synchronous,
        )
        self._current = None
        self._shown = None
        self._pending = None
        self._pending_sec = 0.0
        self._previewed = False
        self._revision = self._library.revision
        self._repeat.disarm()
        self._pump()

    def _layer_to_borrow(self) -> str | None:
        """The first layer with a preset to go back to; the top of the stack
        previews at the highest resolution."""
        slots = self._session.layer_z_order
        layers = self._session.layers
        return next(
            (
                slot
                for slot in slots
                if layers[slot].plays_list or layers[slot].playlist.current is not None
            ),
            next(iter(slots), None),
        )

    def use_on(self, slot: str, path: Path) -> bool:
        """Close the library and play *path* on *slot*, as if browsed there.
        False when the browser or the layer has gone."""
        if self._browser is None or slot not in self._session.layers:
            return False
        collection = self._shown_collection
        self._close(reload=slot != self._borrowed)
        self._mutations.browse_to_preset(slot, path, collection=collection)
        playlist = self._session.layers[slot].playlist
        if collection is not None and playlist.current != path.resolve():
            # It left the collection while it was on trial.
            self._mutations.browse_to_preset(slot, path)
        return True

    def cancel(self) -> None:
        """Close and put back the folder and preset the layer had on opening."""
        slot = self._slot
        snapshot = self._snapshot
        if (
            slot is not None
            and snapshot is not None
            and self._previewed
            and slot in self._session.layers
        ):
            if (
                self._was_switching
                and self._preset_list is not None
                and self._previewing(slot)
            ):
                # The preview stopped the layer's switching; resuming also
                # puts the browse position back.
                self._preset_list.end_preview(slot)
            else:
                self._mutations.restore_browse(slot, snapshot)
        self._close()

    def _previewing(self, slot: str) -> bool:
        if self._preset_list is not None:
            return self._preset_list.previewing(slot)
        return self._session.layers[slot].switching_paused

    def commit(self, path: Path | None = None) -> None:
        """Keep *path*, or the selected preset (playing it now if the preview
        was pending).

        In replace mode the preset also takes the entry's place in the list,
        and keeps playing as a preview.
        """
        browser = self._browser
        slot = self._slot
        replace_index = self._replace_index
        on_choose = self._on_choose
        if path is None and browser is not None:
            path = browser.selected_preset()
        if browser is not None and slot is None:
            if path is None:
                return
            if path != self._shown:
                self._show(path)
            if self._choose_layer is not None:
                self._choose_layer(path)
            return
        if path is not None and (
            path != self._shown or (self._was_switching and not self._previewed)
        ):
            self._show(path)
        self._close()
        if path is None:
            return
        if on_choose is not None:
            on_choose(path)
        elif (
            slot is not None
            and replace_index is not None
            and self._preset_list is not None
        ):
            self._preset_list.replace(slot, replace_index, path)

    def _close(self, *, reload: bool = True) -> None:
        """Close. A borrowed layer goes back as it was; without *reload* it
        waits for the caller to load its next preset."""
        if self._borrowed is not None:
            self._mutations.end_borrow(self._borrowed, reload=reload)
            self._borrowed = None
        else:
            self._mutations.set_audition(None)
        self._browser = None
        self._slot = None
        self._replace_index = None
        self._on_choose = None
        self._current = None
        self._was_switching = False
        self._for_clip = False
        self._snapshot = None
        self._pending = None
        self._jobs.clear()
        self._repeat.disarm()
        self._sync_text_input()

    def _sync_text_input(self) -> None:
        """Text input is on only while the filter field is being edited."""
        editing = self._browser is not None and self._browser.editing
        if editing and not self._text_input_on:
            self._text_input_on = True
            self._start_text_input()
        elif not editing and self._text_input_on:
            self._text_input_on = False
            # A dialog opened over the browser owns text input now.
            if not self._text_input_shared():
                self._stop_text_input()

    # -- listings ------------------------------------------------------------

    def _pump(self) -> None:
        """Start the browser's queued listing, and show any that finished."""
        browser = self._browser
        if browser is None:
            return
        delivered = False
        for job in [job for job in self._jobs if job.done.is_set()]:
            self._jobs.remove(job)
            if job.browser is browser and browser.deliver(job.request, job.rows):
                delivered = True
        if not self._jobs:
            request = browser.take_request()
            if request is not None:
                self._jobs.append(_ListingJob(browser, request))
        if delivered:
            self._after_change()

    def wait_for_listing(self, timeout_sec: float = 5.0) -> None:
        """Block until every queued listing is built and shown (tests)."""
        while self._jobs:
            for job in list(self._jobs):
                job.done.wait(timeout_sec)
            self._pump()

    # -- preview -----------------------------------------------------------

    def _show(self, path: Path) -> None:
        browser = self._browser
        slot = self._slot
        if browser is None:
            return
        if slot is not None:
            self._mutations.browse_to_preset(slot, path, collection=browser.collection)
        else:
            if self._borrowed is None:
                self._borrowed = self._layer_to_borrow()
            if self._borrowed is None:
                return
            self._mutations.borrow_preset(self._borrowed, path)
        self._shown = path
        self._shown_collection = browser.collection
        self._pending = None
        self._previewed = True

    def _after_change(self) -> None:
        browser = self._browser
        if browser is None:
            return
        path = browser.selected_preset()
        if path is None or path == self._shown:
            self._pending = None
            return
        if path != self._pending:
            self._pending = path
            self._pending_sec = 0.0

    def _apply(self, outcome: BrowserOutcome) -> None:
        if outcome is BrowserOutcome.COMMIT:
            self.commit()
            return
        if outcome is BrowserOutcome.CANCEL:
            self.cancel()
            return
        self._run_folder_action(outcome)
        self._sync_text_input()
        self._pump()
        self._after_change()

    def _run_folder_action(self, outcome: BrowserOutcome) -> None:
        actions = self._folder_actions
        browser = self._browser
        if actions is None or browser is None:
            return
        tag = browser.selected_tag
        if outcome is BrowserOutcome.RESTORE_FOLDER:
            folder = browser.selected_restore_folder
            if folder is not None and actions.restore_blacklist is not None:
                actions.restore_blacklist(folder)
            return
        if outcome is BrowserOutcome.NEW_TAG:
            actions.new_tag()
        elif outcome is BrowserOutcome.RENAME_TAG and tag is not None:
            actions.rename_tag(tag)
        elif outcome is BrowserOutcome.DELETE_TAG and tag is not None:
            actions.delete_tag(tag)

    # -- input -------------------------------------------------------------

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        """Apply one key. False leaves it to the editor (``_passes_through``)."""
        browser = self._browser
        if browser is None or event.type != pygame.KEYDOWN:
            return False
        if browser.editing and browser.edit_shortcut(event.key, event.mod):
            self._pump()
            self._apply(BrowserOutcome.NONE)
            return True
        if browser.editing and _word_edit_key(event):
            self._edit_keydown(browser, event)
            return True
        if event.key == pygame.K_UP and mod_alt(event.mod) and not browser.editing:
            self._apply(browser.handle(BrowserAction.PARENT))
            return True
        if _passes_through(
            event,
            editing=browser.editing,
            recording=self._session.timeline.recording,
        ):
            return False
        if browser.editing:
            self._edit_keydown(browser, event)
            return True
        if event.key == pygame.K_s:
            self.toggle_solo()
            return True
        action = browser_action_for(event.key)
        if action is None:
            return True
        self._apply(browser.handle(action))
        if self._browser is not None and action in _REPEAT_ACTIONS:
            self._repeat.on_keydown(event.key, event.mod, on_repeat=self._on_repeat)
        return True

    def _edit_keydown(self, browser: PresetBrowser, event: pygame.event.Event) -> None:
        key = event.key
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_DOWN):
            browser.commit_edit()
        elif key == pygame.K_ESCAPE:
            browser.cancel_edit()
        elif key in _EDIT_KEYS:
            browser.edit_key(key, event.mod)
            self._pump()
            self._repeat.on_keydown(key, event.mod, on_repeat=self._on_edit_repeat)
            return
        else:
            # Characters arrive as text input; the key itself does nothing.
            return
        self._apply(BrowserOutcome.NONE)

    def handle_keyup(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYUP:
            self._repeat.on_keyup(event.key)

    def handle_text_input(self, text: str) -> bool:
        browser = self._browser
        if browser is None or not browser.editing:
            return False
        browser.type_text(text)
        self._pump()
        return True

    def _on_repeat(self, key: int, _mod: int) -> None:
        browser = self._browser
        action = browser_action_for(key)
        if browser is None or browser.editing or action not in _REPEAT_ACTIONS:
            return
        self._apply(browser.handle(action))

    def _on_edit_repeat(self, key: int, mod: int) -> None:
        browser = self._browser
        if browser is not None and browser.editing:
            browser.edit_key(key, mod)
            self._pump()

    def apply_pointer(self, intent: BrowserPointerIntent | None) -> None:
        browser = self._browser
        if browser is None or intent is None:
            return
        kind = intent.kind
        if kind is BrowserPointerKind.CLOSE:
            # Back puts the starting preset back, as Esc does; a double-click
            # on a preset and the main button are the mouse's ways to keep one.
            self.cancel()
            return
        if kind is BrowserPointerKind.USE:
            trying = self._trying()
            if trying is not None:
                self.commit(trying)
            return
        if kind is BrowserPointerKind.SOLO:
            self.toggle_solo()
            return
        if kind is BrowserPointerKind.FILTER_POINTER:
            if intent.text_pointer is not None:
                browser.pointer(intent.text_pointer)
            return
        if kind is BrowserPointerKind.EDIT_FILTER:
            if not browser.editing:
                browser.begin_edit()
            self._apply(BrowserOutcome.NONE)
            return
        # A click away from the field searches for what was typed.
        browser.commit_edit()
        if kind is BrowserPointerKind.SELECT_ROW and intent.index is not None:
            browser.select_row(intent.index)
            self._apply(BrowserOutcome.NONE)
        elif kind is BrowserPointerKind.OPEN_ROW and intent.index is not None:
            browser.select_row(intent.index)
            self._apply(browser.open_selected())
        elif kind is BrowserPointerKind.GOTO_CRUMB and intent.index is not None:
            browser.goto_crumb(intent.index)
            self._apply(BrowserOutcome.NONE)
        else:
            self._apply(BrowserOutcome.NONE)

    # -- per frame ---------------------------------------------------------

    def tick(self, dt_sec: float) -> None:
        browser = self._browser
        if browser is None:
            return
        live = self._slot if self._slot is not None else self._borrowed
        if live is not None and live not in self._session.layers:
            self._close()
            return
        browser.tick(dt_sec)
        self._repeat.tick(dt_sec)
        if self._browser is None:
            return
        if self._library.revision != self._revision:
            self._revision = self._library.revision
            browser.refresh()
        self._pump()
        pending = self._pending
        if pending is None:
            return
        self._pending_sec += dt_sec
        if self._pending_sec >= PREVIEW_DELAY_SEC:
            self._show(pending)
