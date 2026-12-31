"""``mixer`` section: the Mixer's lock, and how it shows the project's layers."""

from __future__ import annotations

from typing import Any

from cleave.config_schema.descriptors import PersistCtx, as_mapping
from cleave.config_schema.render.layout import DEFAULT_RENDER_LAYOUT_LOCKED

# Show the audio line (gain and mix blend) on every Mixer card.
DEFAULT_MIXER_AUDIO_LINE = False
# Holds the Mixer cards and the Washout Guards.
DEFAULT_MIXER_LOCKED = False


def parse_mixer_audio_line(data: dict[str, Any]) -> bool:
    raw = as_mapping(data.get("mixer"), "mixer").get("audio_line", DEFAULT_MIXER_AUDIO_LINE)
    if not isinstance(raw, bool):
        raise ValueError("mixer.audio_line must be true or false")
    return raw


def parse_mixer_locked(data: dict[str, Any]) -> bool:
    """The Mixer's lock. A project saved before it had one had a single lock for
    the Mixer and the split screen, kept as the layout's, which stands in."""
    mixer = as_mapping(data.get("mixer"), "mixer")
    if "locked" not in mixer:
        render = as_mapping(data.get("render"), "render")
        layout = as_mapping(render.get("layout"), "render.layout")
        return bool(layout.get("locked", DEFAULT_RENDER_LAYOUT_LOCKED))
    raw = mixer["locked"]
    if not isinstance(raw, bool):
        raise ValueError("mixer.locked must be true or false")
    return raw


def persist_mixer(ctx: PersistCtx) -> dict[str, Any]:
    return {
        "audio_line": bool(ctx.session.mixer_audio_line),
        "locked": bool(ctx.session.mixer_locked),
    }
