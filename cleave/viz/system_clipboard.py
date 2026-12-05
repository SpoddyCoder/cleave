"""The system clipboard for text fields, through SDL.

Text fields cut, copy, and paste here, so text moves to and from other apps.
A failure reads as an empty clipboard and a write that does nothing.
"""

from __future__ import annotations

from typing import Protocol

import pygame


class ClipboardBackend(Protocol):
    def get_text(self) -> str: ...

    def put_text(self, text: str) -> None: ...


class _SdlClipboard:
    def get_text(self) -> str:
        try:
            text = pygame.scrap.get_text()
        except pygame.error:
            return ""
        return text or ""

    def put_text(self, text: str) -> None:
        try:
            pygame.scrap.put_text(text)
        except pygame.error:
            pass


class MemoryClipboard:
    """A clipboard that lives in this process, for tests."""

    def __init__(self, text: str = "") -> None:
        self.text = text

    def get_text(self) -> str:
        return self.text

    def put_text(self, text: str) -> None:
        self.text = text


_backend: ClipboardBackend = _SdlClipboard()


def set_backend(backend: ClipboardBackend | None) -> None:
    """Use *backend*, or the SDL clipboard again for None."""
    global _backend
    _backend = _SdlClipboard() if backend is None else backend


def get_text() -> str:
    return _backend.get_text()


def put_text(text: str) -> None:
    _backend.put_text(text)
