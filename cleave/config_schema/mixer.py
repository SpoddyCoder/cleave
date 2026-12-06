"""``mixer`` section: how Layout > Mixer shows the project's layers."""

from __future__ import annotations

from typing import Any

from cleave.config_schema.descriptors import PersistCtx, as_mapping

# Show the audio line (gain and mix blend) on every Mixer card.
DEFAULT_MIXER_AUDIO_LINE = False


def parse_mixer_audio_line(data: dict[str, Any]) -> bool:
    raw = as_mapping(data.get("mixer"), "mixer").get("audio_line", DEFAULT_MIXER_AUDIO_LINE)
    if not isinstance(raw, bool):
        raise ValueError("mixer.audio_line must be true or false")
    return raw


def persist_mixer(ctx: PersistCtx) -> dict[str, Any]:
    return {"audio_line": bool(ctx.session.mixer_audio_line)}
