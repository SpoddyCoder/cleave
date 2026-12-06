"""First-run preview quality from the OpenGL renderer string."""

from __future__ import annotations

import pytest

from cleave.preview_quality_default import (
    is_software_renderer,
    offer_software_preview_quality,
)


@pytest.mark.parametrize(
    "renderer",
    (
        "llvmpipe (LLVM 15.0.7, 256 bits)",
        "Mesa softpipe",
        "Software Rasterizer",
        "Mesa swrast",
        "Microsoft Basic Render Driver",
        "GDI Generic",
        "Google SwiftShader",
    ),
)
def test_cpu_renderers_are_software(renderer: str) -> None:
    assert is_software_renderer(renderer)


@pytest.mark.parametrize(
    "renderer",
    (
        "NVIDIA GeForce RTX 4070/PCIe/SSE2",
        "AMD Radeon RX 7800 XT",
        "Intel(R) UHD Graphics 770",
        "D3D12 (NVIDIA GeForce RTX 3060)",
        "",
    ),
)
def test_graphics_cards_are_not_software(renderer: str) -> None:
    assert not is_software_renderer(renderer)


def test_offer_on_a_software_renderer_at_the_default() -> None:
    assert offer_software_preview_quality("full-quality", "llvmpipe")


def test_no_offer_with_a_graphics_card() -> None:
    assert not offer_software_preview_quality("full-quality", "NVIDIA GeForce")


def test_no_offer_once_a_quality_was_chosen() -> None:
    assert not offer_software_preview_quality("balanced", "llvmpipe")
    assert not offer_software_preview_quality("output", "llvmpipe")
