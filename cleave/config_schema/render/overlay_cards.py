"""Turns the opening and closing cards of a v0.5 project into text layers.

Such a project keeps two cards under ``render.overlays``, each with one title,
one body, and its own timing. Here each becomes a text layer with one clip, in
the same look, place, and time, before the overlays are parsed. The next save
writes the text layers and leaves the cards out (``config_snapshot``).
"""

from __future__ import annotations

from typing import Any

from cleave.config_schema.descriptors import as_mapping, require_non_negative_number

# YAML key, then the id and name of the text layer it becomes, front to back.
_CARDS = (
    ("opening-card", "opening_card", "Opening Card"),
    ("closing-card", "closing_card", "Closing Card"),
)
CARD_YAML_KEYS = tuple(key for key, _id, _name in _CARDS)

_APPEAR_AT = 10.0
_DISPLAY_TIME = 30.0
# Length given to a card that was set to show for no time, which stays hidden.
_HIDDEN_CLIP_SEC = 5.0

_STYLE_KEYS = ("font", "font-size", "background-colour")
_ANIMATION_KEYS = ("type", "slide-direction", "duration", "easing")


def cards_to_text_layers(overlays: dict[str, Any]) -> dict[str, Any]:
    """*overlays* with any cards moved to the front of its text layers."""
    if not any(key in overlays for key in CARD_YAML_KEYS):
        return overlays
    layers = overlays.get("text-layers") or []
    if not isinstance(layers, list):
        # Left for the parser to refuse.
        return overlays
    cards = [
        _text_layer(as_mapping(overlays[key], f"render.overlays.{key}"), key, id_, name)
        for key, id_, name in _CARDS
        if key in overlays
        and not any(isinstance(item, dict) and item.get("id") == id_ for item in layers)
    ]
    kept = {key: value for key, value in overlays.items() if key not in CARD_YAML_KEYS}
    return {**kept, "text-layers": [*cards, *layers]}


def _text_layer(card: dict[str, Any], key: str, id_: str, name: str) -> dict[str, Any]:
    label = f"render.overlays.{key}"
    title = as_mapping(card.get("title"), f"{label}.title")
    body = as_mapping(card.get("body"), f"{label}.body")
    animation = as_mapping(card.get("animation"), f"{label}.animation")
    clip, shown = _clip(animation, f"{label}.animation", closing=key == "closing-card")
    enabled = card.get("enabled")
    return {
        "id": id_,
        "name": name,
        "enabled": shown and (enabled is None or bool(enabled)),
        "title": {
            **_style(title),
            "enabled": True,
            "margin-bottom": title.get("margin-bottom"),
        },
        "text": {**_style(body), "align": "left"},
        "animation": _picked(animation, _ANIMATION_KEYS),
        "placement": card.get("placement"),
        "background": card.get("background"),
        "clips": [{**clip, "title": title.get("content"), "text": body.get("content")}],
    }


def _picked(source: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: source[key] for key in keys if key in source}


def _style(block: dict[str, Any]) -> dict[str, Any]:
    colour = block.get("font-colour")
    if colour is None:
        colour = block.get("colour")
    return {**_picked(block, _STYLE_KEYS), "colour": colour}


def _clip(
    animation: dict[str, Any], label: str, *, closing: bool
) -> tuple[dict[str, Any], bool]:
    """The card's times as a clip's, and False when it was never on screen."""
    length = _seconds(animation, "display-time", _DISPLAY_TIME, label)
    shown = length > 0.0
    if not shown:
        length = _HIDDEN_CLIP_SEC
    if not closing:
        start = _seconds(animation, "appear-at", _APPEAR_AT, label)
        return {"start": start, "end": start + length}, shown
    ends_at = animation.get("ends-at")
    if ends_at is None or (isinstance(ends_at, str) and ends_at.strip() == "end"):
        return {"start": f"end-{length:.3f}", "end": "end"}, shown
    end = _seconds(animation, "ends-at", 0.0, label)
    if end <= 0.0:
        return {"start": 0.0, "end": length}, False
    return {"start": max(0.0, end - length), "end": end}, shown


def _seconds(
    animation: dict[str, Any], key: str, default: float, label: str
) -> float:
    raw = animation.get(key)
    if raw is None:
        return default
    return float(require_non_negative_number(raw, f"{label}.{key}"))
