"""Answering the confirm dialog that every delete opens."""

from __future__ import annotations

import pygame

from cleave.viz.modal import ModalHost
from tests.support.viz import keydown


def confirm(host: ModalHost) -> None:
    """Answer an open confirm with its verb button, which starts unfocused
    when the action is destructive."""
    assert host.active
    host.handle_keydown(keydown(pygame.K_LEFT))
    host.handle_keydown(keydown(pygame.K_RETURN))
    assert not host.active
