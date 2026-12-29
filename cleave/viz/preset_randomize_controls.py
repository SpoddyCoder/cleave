"""Randomize presets: one dialog that gives some or all layers a random
preset directory, random presets, or both.

The picks come from :mod:`cleave.preset_randomize`; this module asks, vets
the picks, and applies them as one undo step that also puts back each
layer's own preset and folder.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from cleave.config_schema.layers import preset_switching_trigger_display
from cleave.preset_library import UNFILTERED_CATALOG, PresetCatalog, collection_label
from cleave.preset_list_fill import needed_preset_count
from cleave.preset_randomize import (
    DirectorySource,
    LayerPlan,
    LayerRequest,
    PresetSource,
    RandomizeWhat,
    favourite_sources,
    library_preset_folders,
    plan_randomize,
)
from cleave.preset_screening.vet import Pick, VetResult, vet_notification
from cleave.viz.clip_presets import (
    clip_preset_lock_reason,
    deal_list_onto_clips,
    is_each_clip,
)
from cleave.viz.edit_history import EditHistory, preset_list_scope
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.modal import FormField, FormSpec, FormValues, InfoTable, ModalHost
from cleave.viz.strip_rows import row_name
from cleave.viz.pick_vet_controls import PickVetController
from cleave.viz.preset_list_populate import (
    apply_picks,
    browse_pool,
    browse_source,
    on_segment_populate_count,
)
from cleave.viz.preset_switching import layer_notification
from cleave.viz.session import TuningSession
from cleave.viz.take_waits import CHANGE_PRESETS, waits_for_take

_WHATS: tuple[tuple[RandomizeWhat, str, str], ...] = (
    ("both", "directory and presets", "a new preset directory, and new presets from it."),
    (
        "directory",
        "directory only (keep presets)",
        "a new preset directory to browse and populate from; the presets stay. "
        "A visualizer that never switches keeps its folder, since its preset sets it.",
    ),
    (
        "presets",
        "presets only (keep each directory)",
        "new presets from the directory each visualizer already uses.",
    ),
)

_SOURCES: tuple[tuple[DirectorySource, str, str], ...] = (
    ("library", "anywhere in the library", "any folder that holds presets, from the whole library."),
    (
        "inside",
        "inside each visualizer's current directory",
        "a folder below the one the visualizer uses now. A visualizer with none below keeps its folder.",
    ),
    (
        "favourites",
        "my favourites",
        "All favourites or one of your favourite tags, picked at random.",
    ),
)

_SAME_HELP = (
    "Gives every chosen visualizer the same directory, for a matching look. "
    "The visualizers still get different presets while the directory has enough.",
)


def _layer_field_id(slot: str) -> str:
    return f"layer:{slot}"


@dataclass(frozen=True)
class _Choices:
    slots: tuple[str, ...]
    what: RandomizeWhat
    source: DirectorySource
    same_directory: bool


class PresetRandomizeController:
    """The Randomize presets dialog and what it applies."""

    def __init__(
        self,
        session: TuningSession,
        preset_root: Path,
        project_dir: Path | None,
        duration_sec: float,
        modal_host: ModalHost,
        layer_bindings: LiveLayerBindings | None,
        layer_mutations: LayerMutations,
        *,
        history: EditHistory,
        catalog: PresetCatalog = UNFILTERED_CATALOG,
        vetter: PickVetController | None = None,
        on_notification: Callable[[str], None] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.session = session
        self.preset_root = preset_root
        self.project_dir = project_dir
        self.duration_sec = duration_sec
        self._modal = modal_host
        self._layer_bindings = layer_bindings
        self._layer_mutations = layer_mutations
        self._history = history
        self._catalog = catalog
        self._vetter = vetter
        self._on_notification = on_notification
        self._rng = rng or random.Random()
        # The last confirmed choices, for this session (layer ticks follow
        # where the dialog opens from).
        self._last_what: RandomizeWhat = "both"
        self._last_source: DirectorySource = "library"
        self._last_same = False

    # -- which layers -----------------------------------------------------

    def refusal(self, slot: str) -> str | None:
        """Why the layer cannot be randomized, or None when it can."""
        layer = self.session.layers[slot]
        if layer.locked:
            return "locked"
        if clip_preset_lock_reason(self.session, slot) is not None:
            return "timeline locked"
        return None

    def _changes(self, slot: str, what: RandomizeWhat) -> bool:
        """Whether *what* changes anything on the layer."""
        return not (
            what == "directory"
            and self.session.layers[slot].preset_switching_trigger == "off"
        )

    def _count(self, slot: str) -> int:
        layer = self.session.layers[slot]
        trigger = layer.preset_switching_trigger
        if trigger == "off":
            return 1
        if trigger == "timeline":
            return on_segment_populate_count(self.session, slot)
        return needed_preset_count(
            song_duration_sec=self.duration_sec,
            preset_duration=layer.preset_duration,
            trigger=trigger,
        )

    def _gets(self, slot: str, what: RandomizeWhat) -> str:
        """What the layer gets, for the dialog's table."""
        if not self._changes(slot, what):
            return "keeps its preset"
        if what == "directory":
            return "new directory"
        trigger = self.session.layers[slot].preset_switching_trigger
        count = self._count(slot)
        if trigger == "off":
            return "new preset"
        if trigger == "timeline":
            return "1 clip" if count == 1 else f"{count} clips"
        return "1 preset" if count == 1 else f"up to {count} presets"

    # -- the dialog -------------------------------------------------------

    def prompt(self, slot: str | None = None) -> None:
        """Open the dialog with *slot* ticked, or every layer it may change."""
        if self.project_dir is None:
            return
        if waits_for_take(self.session, CHANGE_PRESETS, self._notify):
            return
        slots = tuple(self.session.layer_z_order)
        has_favourites = bool(favourite_sources(self._catalog))
        sources = tuple(s for s in _SOURCES if has_favourites or s[0] != "favourites")
        source_ids = tuple(s[0] for s in sources)
        last_source = self._last_source if self._last_source in source_ids else "library"
        fields: list[FormField] = []
        for each in slots:
            label = row_name(self.session, each)
            refusal = self.refusal(each)
            if refusal is not None:
                fields.append(
                    FormField(
                        _layer_field_id(each),
                        label,
                        (refusal,),
                        section="Visualizers",
                        locked=True,
                        help=("Unlock the visualizer to randomize it.",),
                    )
                )
                continue
            ticked = slot is None or slot == each
            fields.append(
                FormField(
                    _layer_field_id(each),
                    label,
                    ("off", "on"),
                    1 if ticked else 0,
                    section="Visualizers",
                    checkbox=True,
                    help=("Tick each visualizer to randomize.",),
                )
            )

        whats = tuple(w[0] for w in _WHATS)
        fields.append(
            FormField(
                "what",
                "randomize",
                tuple(w[1] for w in _WHATS),
                whats.index(self._last_what),
                section="Options",
                help=("What each chosen visualizer gets.",),
                option_help=tuple(w[2] for w in _WHATS),
                vertical=True,
            )
        )

        def changes_directory(values: FormValues) -> bool:
            return whats[values["what"]] != "presets"

        fields.append(
            FormField(
                "source",
                "directory from",
                tuple(s[1] for s in sources),
                source_ids.index(last_source),
                section="Options",
                visible=changes_directory,
                help=("Where the new directories come from.",),
                option_help=tuple(s[2] for s in sources),
                vertical=True,
            )
        )
        fields.append(
            FormField(
                "same",
                "same directory for every visualizer",
                ("off", "on"),
                1 if self._last_same else 0,
                visible=lambda values: changes_directory(values)
                and source_ids[values["source"]] != "inside",
                section="Options",
                checkbox=True,
                help=_SAME_HELP,
            )
        )

        def choices(values: FormValues) -> _Choices:
            what = whats[values["what"]]
            return _Choices(
                slots=tuple(
                    each
                    for each in slots
                    if self.refusal(each) is None
                    and values.get(_layer_field_id(each)) == 1
                ),
                what=what,
                source=source_ids[values["source"]],
                same_directory=bool(values["same"]) and source_ids[values["source"]] != "inside",
            )

        for each in slots:
            if self._layer_bindings is not None:
                self._layer_bindings.lock_preset_for_modal(each)
        self._modal.prompt_form(
            FormSpec(
                title="Randomize presets",
                fields=tuple(fields),
                confirm_label="Randomize",
                on_confirm=lambda values: self._confirm(choices(values)),
                on_cancel=self._unlock_all,
                info=lambda values: self._info(choices(values), slots),
                table=lambda values: self._table(choices(values)),
                help=(
                    "Gives the chosen visualizers a random preset directory, random presets, or both. "
                    "A visualizer that never switches gets a new preset; a switching visualizer gets a new "
                    "list, and on timeline clip every clip gets a new preset. No two visualizers "
                    "get the same preset while the directory has others. Ctrl+Z undoes it all.",
                ),
            )
        )

    def _info(self, choices: _Choices, slots: Sequence[str]) -> str | None:
        changing = [s for s in choices.slots if self._changes(s, choices.what)]
        lines: list[str] = []
        if not choices.slots:
            lines.append("Tick at least one visualizer")
        elif not changing:
            lines.append("Nothing to change on the ticked visualizers")
        else:
            noun = "1 visualizer" if len(changing) == 1 else f"{len(changing)} visualizers"
            lines.append(f"Changes {noun}")
        skipped = [s for s in slots if self.refusal(s) is not None]
        if skipped:
            numbers = ", ".join(str(self.session.layer_z_order.index(s) + 1) for s in skipped)
            noun = "Visualizer" if len(skipped) == 1 else "Visualizers"
            verb = "is" if len(skipped) == 1 else "are"
            lines.append(f"{noun} {numbers} {verb} locked and left as they are")
        return "\n".join(lines)

    def _table(self, choices: _Choices) -> InfoTable | None:
        if not choices.slots:
            return None
        return InfoTable(
            rows=tuple(
                (
                    row_name(self.session, slot),
                    (
                        preset_switching_trigger_display(
                            self.session.layers[slot].preset_switching_trigger
                        ),
                        self._gets(slot, choices.what),
                    ),
                )
                for slot in choices.slots
            ),
        )

    # -- applying ---------------------------------------------------------

    def _confirm(self, choices: _Choices) -> None:
        self._last_what = choices.what
        self._last_source = choices.source
        self._last_same = choices.same_directory
        try:
            slots = [
                s
                for s in choices.slots
                if self.refusal(s) is None and self._changes(s, choices.what)
            ]
            if not slots or self.project_dir is None:
                self._notify("Nothing to randomize")
                self._unlock_all()
                return
            self._resume_previews(slots)
            plans = self._plan(slots, choices)
        except BaseException:
            self._unlock_all()
            raise
        picks = [
            Pick(path, self._pool(plan))
            for plan in plans
            for path in plan.presets
        ]
        self._vet(picks, lambda result: self._finish(plans, result))

    def _pool(self, plan: LayerPlan) -> tuple[Path, ...]:
        """Where a replacement for one of *plan*'s presets may come from."""
        if plan.source is not None:
            return plan.source.presets
        return tuple(browse_pool(self.session.layers[plan.slot].playlist))

    def _resume_previews(self, slots: Sequence[str]) -> None:
        """End any preview, so each layer starts from the folder its list uses."""
        if self._layer_bindings is None:
            return
        for slot in slots:
            layer = self.session.layers[slot]
            if layer.preset_switching_trigger != "off" and layer.switching_paused:
                self._layer_bindings.on_switching_resume(slot)

    def _request(self, slot: str) -> LayerRequest:
        layer = self.session.layers[slot]
        playlist = layer.playlist
        trigger = layer.preset_switching_trigger
        return LayerRequest(
            slot,
            self._count(slot),
            browse_source(playlist),
            repeat=trigger == "timeline",
            avoid=playlist.current if trigger == "off" else None,
        )

    def _plan(self, slots: Sequence[str], choices: _Choices) -> list[LayerPlan]:
        changes_directory = choices.what != "presets"
        folders = (
            library_preset_folders(self._catalog, self.preset_root)
            if changes_directory and choices.source != "favourites"
            else {}
        )
        favourites = (
            favourite_sources(self._catalog)
            if changes_directory and choices.source == "favourites"
            else ()
        )
        return plan_randomize(
            [self._request(slot) for slot in slots],
            what=choices.what,
            source=choices.source,
            same_directory=choices.same_directory,
            folders=folders,
            favourites=favourites,
            rng=self._rng,
        )

    def _vet(self, picks: list[Pick], then: Callable[[VetResult], None]) -> None:
        if self._vetter is None or not picks:
            then(VetResult(aligned=[pick.source for pick in picks]))
            return
        self._vetter.vet(picks, then)

    def _finish(self, plans: Sequence[LayerPlan], result: VetResult) -> None:
        try:
            if result.cancelled:
                return
            vetted = list(result.aligned)
            changed: list[str] = []
            with self._history.recording(
                "Randomize presets",
                scope=preset_list_scope(plans[0].slot),
                restores_browse=True,
            ) as edit:
                for plan in plans:
                    presets = [p for p in vetted[: len(plan.presets)] if p is not None]
                    vetted = vetted[len(plan.presets) :]
                    if self._apply(plan, presets):
                        changed.append(plan.slot)
            if edit.refused is not None:
                return
            if self._layer_bindings is not None:
                for slot in changed:
                    if self.session.layers[slot].preset_switching_trigger != "off":
                        self._layer_bindings.on_preset_switching_change(slot)
            self._report(changed, plans, result)
        finally:
            self._unlock_all()

    def _apply(self, plan: LayerPlan, presets: Sequence[Path]) -> bool:
        """Give one layer its plan. False when the plan had nothing for it."""
        slot = plan.slot
        layer = self.session.layers[slot]
        source = plan.source
        if layer.preset_switching_trigger == "off":
            if not presets:
                return False
            collection = (
                source.collection if source is not None else layer.playlist.collection
            )
            self._layer_mutations.browse_to_preset(slot, presets[0], collection=collection)
            return True
        if source is None and not presets:
            return False
        if source is not None:
            self._layer_mutations.move_browse(
                slot, folder=source.folder, collection=source.collection
            )
        if presets and self.project_dir is not None:
            apply_picks(
                self.session,
                slot,
                project_dir=self.project_dir,
                picks=[Pick(path) for path in presets],
            )
            if is_each_clip(self.session, slot):
                deal_list_onto_clips(self.session, slot, self.duration_sec)
        return True

    def _report(
        self, changed: Sequence[str], plans: Sequence[LayerPlan], result: VetResult
    ) -> None:
        note = vet_notification(result)
        if not changed:
            self._notify(note or "No presets to randomize")
            return
        if len(changed) == 1:
            slot = changed[0]
            plan = next(p for p in plans if p.slot == slot)
            message = "Randomized presets"
            if plan.source is not None:
                message += f" from {self._source_name(plan.source)}"
            self._notify(
                layer_notification(self.session.layer_z_order, slot, note or message)
            )
            return
        folders = {self._source_name(p.source) for p in plans if p.source is not None}
        message = f"Randomized presets on {len(changed)} visualizers"
        if len(folders) == 1:
            message += f" from {folders.pop()}"
        self._notify(note or message)

    def _source_name(self, source: PresetSource) -> str:
        if source.collection is not None:
            return collection_label(source.collection)
        return source.folder.name if source.folder is not None else ""

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)

    def _unlock_all(self) -> None:
        if self._layer_bindings is None:
            return
        for slot in self.session.layer_z_order:
            self._layer_bindings.unlock_preset_after_modal(slot)
