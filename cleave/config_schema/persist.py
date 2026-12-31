"""Session persist payload: layers, mixer, render, and timeline."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from cleave.config_schema.descriptors import PersistCtx
from cleave.config_schema.layers import persist_layers
from cleave.config_schema.mixer import persist_mixer
from cleave.config_schema.render import persist_render
from cleave.config_schema.timeline import persist_timeline


def persisted_session_payload(
    cfg: Any,
    session: Any,
    *,
    layer_order: Sequence[str] | None = None,
    in_split: Mapping[str, bool] | None = None,
    text_clips: bool = True,
) -> dict[str, Any]:
    """The project file for *session*. *layer_order* is another order for the
    layers and the Post-FX line than the session's, and *in_split* other settings for
    whether visualizers are in the split screen. *text_clips* off leaves out the clips
    of the text layers, for a caller that compares them itself."""
    cfg_dir = getattr(cfg, "config_path", None)
    cfg_dir = cfg_dir.parent if cfg_dir is not None else None
    ctx = PersistCtx(
        cfg=cfg,
        session=session,
        cfg_dir=cfg_dir,
        text_clips=text_clips,
        in_split=in_split or {},
    )
    return {
        "layers": persist_layers(ctx, layer_order or session.layer_order),
        "mixer": persist_mixer(ctx),
        "render": persist_render(ctx),
        "timeline": persist_timeline(ctx),
    }
