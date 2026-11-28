"""Preset checks: find presets that fail to load (and, later, render badly).

Pygame-free except ``runner`` and ``worker``, which run in the checker child
process (``cleave check-presets --worker``) with their own hidden GL window.
"""
