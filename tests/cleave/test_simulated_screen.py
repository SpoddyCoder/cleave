"""Tests for the simulated screen dev tool (cleave/simulated_screen.py)."""

from __future__ import annotations

import pytest

from cleave.simulated_screen import (
    SIMULATED_SCREEN_ENV,
    parse_screen_size,
    requested_simulated_screen,
    simulated_display_area,
    simulated_screen_notice,
)


def test_parse_screen_size_reads_width_by_height_and_rejects_the_rest() -> None:
    assert parse_screen_size("2560x1440") == (2560, 1440)
    assert parse_screen_size(" 3840X2160 ") == (3840, 2160)
    for bad in ("2560", "2560x", "axb", "100x100"):
        with pytest.raises(ValueError):
            parse_screen_size(bad)


def test_requested_simulated_screen_prefers_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(SIMULATED_SCREEN_ENV, raising=False)
    assert requested_simulated_screen("off") is None
    assert requested_simulated_screen("3440x1440") == (3440, 1440)
    monkeypatch.setenv(SIMULATED_SCREEN_ENV, "5120x1440")
    assert requested_simulated_screen("off") == (5120, 1440)
    assert requested_simulated_screen("1920x1080") == (5120, 1440)
    monkeypatch.setenv(SIMULATED_SCREEN_ENV, "off")
    assert requested_simulated_screen("1920x1080") == (1920, 1080)
    monkeypatch.setenv(SIMULATED_SCREEN_ENV, "nonsense")
    assert requested_simulated_screen("off") is None


def test_simulated_display_area_centres_in_the_real_area_or_keeps_its_corner() -> None:
    real = (0, 0, 2560, 1392)
    assert simulated_display_area(real, (1920, 1080)) == (320, 156, 1920, 1080)
    assert simulated_display_area(real, (3840, 2160)) == (0, 0, 3840, 2160)
    assert simulated_display_area(None, (1920, 1080)) == (0, 0, 1920, 1080)


def test_simulated_screen_notice_says_when_it_does_not_fit() -> None:
    fits = simulated_screen_notice((1920, 1080), (0, 0, 2560, 1392))
    assert fits == "Simulating a 1920x1080 screen (Settings > Dev Tools)"
    too_big = simulated_screen_notice((5120, 1440), (0, 0, 2560, 1392))
    assert too_big.startswith("Simulating a 5120x1440 screen")
    assert "bigger than this one" in too_big
