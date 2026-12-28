"""What the overlay holds: the opening and closing cards, then text tracks.

An overlay item is named by a key: a card's name, or ``text_track:<id>``.
Inspector rows, navigator pages, undo steps, and the box on the preview all
use it, so a card and a text track share them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from cleave.config import RenderOverlayCardConfig, RenderTextTrackConfig
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_TEXT_TRACK_NAME,
    OVERLAY_CARD_NAMES,
    TextAlign,
    new_text_track,
)
from cleave.placement import CardPlacement
from cleave.text_tracks import TextClip, nearest_text_clip, text_clip_at
from cleave.viz.editor_mode_controls import render_sections_active
from cleave.viz.overlay_cards import build_live_overlay_config, text_clip_card_config
from cleave.viz.session import OverlaysRuntime, TuningSession

_TEXT_TRACK_PREFIX = "text_track:"


def text_track_key(track_id: str) -> str:
    return f"{_TEXT_TRACK_PREFIX}{track_id}"


def text_track_id_of(key: str | None) -> str | None:
    """The id of the text track *key* names, or None for a card."""
    if key is None or not key.startswith(_TEXT_TRACK_PREFIX):
        return None
    return key[len(_TEXT_TRACK_PREFIX) :]


def find_text_track(
    overlays: OverlaysRuntime, track_id: str
) -> RenderTextTrackConfig | None:
    return next((t for t in overlays.text_tracks if t.id == track_id), None)


def text_track_label(track: RenderTextTrackConfig) -> str:
    """The track's name for a label or breadcrumb: on one line, and without the
    marks that ImGui (``##``) and breadcrumbs (``>``) give a meaning."""
    name = " ".join(track.name.replace("##", "# #").replace(">", "-").split())
    return name or DEFAULT_RENDER_TEXT_TRACK_NAME


def current_text_clip(
    overlays: OverlaysRuntime, track: RenderTextTrackConfig, t_sec: float
) -> TextClip | None:
    """The clip the track's page and box are about: the selected one, else the
    one at the playhead, else the nearest. None on a track with no clips."""
    selected = overlays.selected_text_clip
    if selected is not None and selected[0] == track.id:
        for clip in track.clips:
            if clip.start == selected[1]:
                return clip
    return nearest_text_clip(track.clips, t_sec)


@dataclass(frozen=True)
class TextTrackLook:
    """A text track's settings under the names a card's have.

    Its words take the place of a card's body.
    """

    enabled: bool
    placement: CardPlacement
    animation: Any
    body_font: str
    body_font_size: int
    body_colour: tuple[int, int, int]
    body_background_colour: tuple[int, int, int] | None
    align: TextAlign
    background_colour: tuple[int, int, int]
    background_padding: int
    opacity_pct: int
    border_colour: tuple[int, int, int]
    border_width: int


def text_track_look(track: RenderTextTrackConfig) -> TextTrackLook:
    text, background = track.text, track.background
    return TextTrackLook(
        enabled=track.enabled,
        placement=track.placement,
        animation=track.animation,
        body_font=text.font,
        body_font_size=text.font_size,
        body_colour=text.colour,
        body_background_colour=text.background_colour,
        align=text.align,
        background_colour=background.colour,
        background_padding=background.padding,
        opacity_pct=int(round(background.opacity * 100)),
        border_colour=background.border.colour,
        border_width=background.border.width,
    )


def with_look(track: RenderTextTrackConfig, look: TextTrackLook) -> RenderTextTrackConfig:
    """*track* with *look*. Its words, times, and name stay."""
    return replace(
        track,
        enabled=look.enabled,
        placement=look.placement,
        animation=look.animation,
        text=replace(
            track.text,
            font=look.body_font,
            font_size=look.body_font_size,
            colour=look.body_colour,
            background_colour=look.body_background_colour,
            align=look.align,
        ),
        background=replace(
            track.background,
            colour=look.background_colour,
            padding=look.background_padding,
            opacity=look.opacity_pct / 100.0,
            border=replace(
                track.background.border,
                colour=look.border_colour,
                width=look.border_width,
            ),
        ),
    )


def swap_text_track(
    overlays: OverlaysRuntime, track: RenderTextTrackConfig
) -> None:
    """Put *track* in place of the one with its id. Nothing when that is gone."""
    for index, current in enumerate(overlays.text_tracks):
        if current.id == track.id:
            overlays.text_tracks[index] = track


def blank_text_track(track_id: str) -> RenderTextTrackConfig:
    return new_text_track(track_id, DEFAULT_RENDER_TEXT_TRACK_NAME, ())


def text_track_or_blank(
    overlays: OverlaysRuntime, track_id: str
) -> RenderTextTrackConfig:
    """The track, or an empty default one for a row that outlives its track
    by a frame, as when Undo takes it away under a held key."""
    return find_text_track(overlays, track_id) or blank_text_track(
        track_id
    )


def text_track_card_config(
    track: RenderTextTrackConfig, clip: TextClip | None, song_duration: float | None
) -> RenderOverlayCardConfig:
    """What to measure the track by: *clip*, or no words on an empty track."""
    return text_clip_card_config(track, clip or TextClip(0.0, 0.0, ""), song_duration)


def item_card_config(
    session: TuningSession, key: str, now: float, song_duration: float
) -> RenderOverlayCardConfig | None:
    """How the item draws: a card, or a text track's current clip.

    None for one that has nothing to show: a track with no clips, or one that
    is gone.
    """
    track_id = text_track_id_of(key)
    if track_id is None:
        return build_live_overlay_config(getattr(session.overlays, key))
    track = find_text_track(session.overlays, track_id)
    if track is None:
        return None
    clip = current_text_clip(session.overlays, track, now)
    return None if clip is None else text_clip_card_config(track, clip, song_duration)


def item_enabled(session: TuningSession, key: str) -> bool:
    track_id = text_track_id_of(key)
    if track_id is None:
        return bool(getattr(session.overlays, key).enabled)
    track = find_text_track(session.overlays, track_id)
    return track is not None and track.enabled


def held_text_clip(
    overlays: OverlaysRuntime,
    track: RenderTextTrackConfig,
    t_sec: float,
    *,
    held: bool,
) -> TextClip | None:
    """The clip *track* shows at *t_sec*, or its current one while *held*."""
    if held:
        return current_text_clip(overlays, track, t_sec)
    return text_clip_at(track.clips, t_sec)


def item_drawn(session: TuningSession, key: str) -> bool:
    """False for an item that is off, and for every one in preset curation."""
    return render_sections_active(session) and item_enabled(session, key)


def overlay_item_keys(overlays: OverlaysRuntime) -> Sequence[str]:
    return (
        *OVERLAY_CARD_NAMES,
        *(text_track_key(track.id) for track in overlays.text_tracks),
    )
