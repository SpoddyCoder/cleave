"""The fill budget: how full a frame each preset Generate picks may leave.

Stacked layers wash out when several of them fill the frame, so at any moment
at most one preset may be more than mostly black, and it belongs to the layer
that leads. How far it may go depends on the section it leads in and on
Generate's frame fill choice, which may also give an intense section room for
a second. A preset that never shares the screen may be anything, except that
airy never picks a full one.

Pure planning: spans in, the bands each span may draw from out.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

from cleave.preset_traits import FILL_BANDS, FillBand
from cleave.song_markers import SongSection
from cleave.timeline_presets.frame_fill import DEFAULT_TIMELINE_PRESET_FRAME_FILL, FrameFill

Interval = tuple[float, float]

ANY: tuple[FillBand, ...] = FILL_BANDS
DARK: tuple[FillBand, ...] = ("mostly black",)

_CALM: tuple[FillBand, ...] = ("mostly black", "medium")
_USUAL: tuple[FillBand, ...] = ("medium",)
_BIG: tuple[FillBand, ...] = ("medium", "full")
_SECTION_BANDS: dict[str, tuple[FillBand, ...]] = {
    "intro": _CALM,
    "breakdown": _CALM,
    "outro": _CALM,
    "chorus": _BIG,
    "drop": _BIG,
}

# A lead reaching into a section for no longer than this does not belong to it:
# clip edges are snapped to bars, and song markers may sit between them.
_SECTION_SLACK_SEC = 2.0

# How far a second medium preset may fade out past the intense sections it
# belongs to: about a bar, the length of a soft cut.
_SECOND_SLACK_SEC = 4.0

_INTENSE = ("intense", "very intense")


@dataclass(frozen=True)
class PresetSpan:
    """One preset's time on screen.

    ``shown`` is when it is visible, fades and soft cuts included; ``leads``
    is when its layer leads. ``fixed`` is the band of a preset already chosen
    (a kept list, a locked layer), None for one still to be picked.
    ``free_running`` marks a layer that switches presets at times nobody plans,
    so its span stands for all of its presets.
    """

    key: Hashable
    shown: tuple[Interval, ...]
    leads: tuple[Interval, ...] = ()
    fixed: FillBand | None = None
    free_running: bool = False


def _length(intervals: Sequence[Interval]) -> float:
    return sum(end - start for start, end in intervals)


def _overlap(a: Sequence[Interval], b: Sequence[Interval]) -> bool:
    return any(s1 < e2 - 1e-6 and s2 < e1 - 1e-6 for s1, e1 in a for s2, e2 in b)


def lead_bands(
    leads: Sequence[Interval],
    sections: Sequence[SongSection],
    frame_fill: FrameFill = DEFAULT_TIMELINE_PRESET_FRAME_FILL,
) -> tuple[FillBand, ...]:
    """What a preset leading during *leads* may be: the bands every section it
    leads in allows, which always include medium. Airy leaves out full, and
    full allows it everywhere."""
    if frame_fill == "full":
        return _BIG
    allowed = list(ANY)
    judged = False
    for section in sections:
        inside = _length(
            [
                (max(start, section.start), min(end, section.end))
                for start, end in leads
                if min(end, section.end) > max(start, section.start)
            ]
        )
        if inside > _SECTION_SLACK_SEC:
            judged = True
            bands = _SECTION_BANDS.get(section.section_type, _USUAL)
            allowed = [band for band in allowed if band in bands]
    if not judged:
        return _USUAL
    if frame_fill == "airy":
        allowed = [band for band in allowed if band != "full"]
    return tuple(allowed)


def _has_second_place(
    span: PresetSpan, bright: Sequence[PresetSpan], sections: Sequence[SongSection]
) -> bool:
    """Whether *span* fits beside one fuller preset: it shows only while the
    song is intense, and at no moment are two of *bright* already on."""
    intense = [
        (max(start, section.start), min(end, section.end))
        for section in sections
        if section.intensity in _INTENSE
        for start, end in span.shown
        if min(end, section.end) > max(start, section.start)
    ]
    if not intense or _length(span.shown) - _length(intense) > _SECOND_SLACK_SEC:
        return False
    on = [
        (max(start, a), min(end, b))
        for other in bright
        for a, b in other.shown
        for start, end in span.shown
        if min(end, b) > max(start, a)
    ]
    return not any(
        _overlap([one], [two]) for index, one in enumerate(on) for two in on[index + 1 :]
    )


def plan_fill_bands(
    spans: Sequence[PresetSpan],
    sections: Sequence[SongSection],
    frame_fill: FrameFill = DEFAULT_TIMELINE_PRESET_FRAME_FILL,
) -> dict[Hashable, tuple[FillBand, ...]]:
    """The bands each span still to be picked may draw from, by span key.

    The one place for a fuller preset goes to presets already chosen, then to
    the leading spans, longest lead first. A leading span whose time is taken
    is mostly black, like every span that does not lead. With *frame_fill*
    full, one of them at a time may be medium while the song is intense.
    """
    bright = [span for span in spans if span.fixed not in (None, "mostly black")]
    bands: dict[Hashable, tuple[FillBand, ...]] = {}
    for span in sorted(
        (s for s in spans if s.fixed is None),
        key=lambda s: (-_length(s.leads), s.shown[0][0] if s.shown else 0.0),
    ):
        others = [other for other in spans if other.key != span.key]
        if not any(_overlap(span.shown, other.shown) for other in others):
            bands[span.key] = _CALM if frame_fill == "airy" else ANY
            continue
        may_lead = bool(span.leads) and not any(
            _overlap(span.shown, other.shown) for other in bright
        )
        if may_lead:
            bands[span.key] = (
                _USUAL
                if span.free_running and frame_fill != "full"
                else lead_bands(span.leads, sections, frame_fill)
            )
        elif frame_fill == "full" and _has_second_place(span, bright, sections):
            bands[span.key] = _USUAL
        else:
            bands[span.key] = DARK
            continue
        bright.append(span)
    return bands
