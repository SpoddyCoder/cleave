"""Cue roles: what a layer is doing during one timeline clip."""

from __future__ import annotations

from typing import Literal

CueRole = Literal["bed", "pulse", "lead", "accent"]

CUE_ROLES: tuple[CueRole, ...] = ("bed", "pulse", "lead", "accent")
