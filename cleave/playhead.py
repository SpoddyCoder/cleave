"""Playhead jumps: how far song time may move in one frame before it is a seek."""

from __future__ import annotations

SEEK_JUMP_SEC = 0.25
"""A forward step longer than this in one frame is a seek, not playback."""
